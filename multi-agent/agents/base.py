"""
Base Agent class.

A real agent in this system has:
  1. Its own system prompt
  2. Its own tool whitelist (`allowed_tools`) — enforced at TWO points:
     (a) when making the API call, only whitelisted tools are sent,
     (b) when handling returned tool_use blocks, non-whitelisted ones are refused
  3. Its own model choice
  4. Its own context — does not see other agents' raw context
  5. Returns a typed Pydantic message, not free text

The agent supports two execution modes:

  - **Live mode** (default when ANTHROPIC_API_KEY is set): real Anthropic
    `messages.create` calls. If the agent has tools whitelisted, it runs a
    full tool_use loop — receiving tool_use blocks, dispatching them to
    server-side tools (web_search, web_fetch) or client-side tools
    (perplexity_search etc.), feeding tool_result back, looping until the
    model returns a final answer.

  - **Replay/dry-run mode**: returns canned fixtures from `fixtures/<run_id>/`.
    No API calls. No tool calls. Used for offline judging and CI tests.
"""

from __future__ import annotations
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Type, TypeVar
from pydantic import BaseModel

from .tools import Tool, get_tool

try:
    from anthropic import Anthropic
except ImportError:  # tests can import without the SDK installed
    Anthropic = None  # type: ignore

T = TypeVar("T", bound=BaseModel)


# Maximum number of tool_use rounds within a single agent call. Prevents
# runaway loops if a model decides to keep calling tools forever.
MAX_TOOL_ROUNDS = 8


@dataclass
class AgentTelemetry:
    """Per-call telemetry surfaced to the orchestrator and recorded in the
    transcript so the website can show what the agent actually did."""

    tokens_in: int = 0
    tokens_out: int = 0
    ms: int = 0
    fixture: bool = False
    tool_calls: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "ms": self.ms,
            "fixture": self.fixture,
            "tool_calls": self.tool_calls,
        }


class Agent:
    """Base class. Subclass and override system_prompt, output_schema,
    and (optionally) allowed_tools."""

    name: str = "agent"
    model: str = "claude-sonnet-4-5"
    output_schema: Type[BaseModel]
    system_prompt: str = ""

    # The tool whitelist. Empty list (the default) = no tool access.
    # Subclasses override to grant access to specific tools.
    # Whitelisting happens by NAME so configuration is auditable.
    allowed_tools: list[str] = []

    def __init__(self, client: Any | None = None, dry_run: bool = False):
        self.dry_run = dry_run
        if not dry_run and client is None and Anthropic is not None:
            client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.client = client

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------
    def run(self, input_payload: dict | BaseModel, run_id: str) -> tuple[BaseModel, dict]:
        """Run this agent on the given input. Returns (typed_output, telemetry)."""
        if isinstance(input_payload, BaseModel):
            input_payload = input_payload.model_dump(mode="json")

        if self.dry_run:
            return self._fixture_response(run_id), AgentTelemetry(fixture=True).as_dict()

        return self._run_live(input_payload)

    # -----------------------------------------------------------------------
    # Live execution — handles both pure-text and tool-using agents
    # -----------------------------------------------------------------------
    def _run_live(self, input_payload: dict) -> tuple[BaseModel, dict]:
        prompt = self._compose_user_prompt(input_payload)
        system = self._compose_system_prompt()
        tools = self._resolve_tools()

        telemetry = AgentTelemetry()
        messages = [{"role": "user", "content": prompt}]
        t0 = time.time()

        for round_idx in range(MAX_TOOL_ROUNDS):
            api_kwargs = {
                "model": self.model,
                "max_tokens": 4096,
                "system": system,
                "messages": messages,
            }
            if tools:
                api_kwargs["tools"] = [t.to_anthropic_definition() for t in tools]

            response = self.client.messages.create(**api_kwargs)
            telemetry.tokens_in += response.usage.input_tokens
            telemetry.tokens_out += response.usage.output_tokens

            # If the model is done (no tool_use blocks), we're done.
            if response.stop_reason != "tool_use":
                telemetry.ms = int((time.time() - t0) * 1000)
                text = self._extract_text(response.content)
                parsed = self.output_schema.model_validate_json(self._strip_code_fence(text))
                return parsed, telemetry.as_dict()

            # Otherwise: collect tool_use blocks, execute, feed results back.
            messages.append({"role": "assistant", "content": response.content})
            tool_results = self._dispatch_tool_uses(response.content, telemetry)
            messages.append({"role": "user", "content": tool_results})

        # Hit the round cap — fail loud rather than silently truncating.
        raise RuntimeError(
            f"Agent {self.name} exceeded MAX_TOOL_ROUNDS={MAX_TOOL_ROUNDS}. "
            "Probable cause: tool_use loop did not converge."
        )

    # -----------------------------------------------------------------------
    # Tool dispatch — defense layer (b) of the whitelist
    # -----------------------------------------------------------------------
    def _dispatch_tool_uses(self, content_blocks: list, telemetry: AgentTelemetry) -> list[dict]:
        """For each tool_use block in the assistant message, execute the tool
        (only if it's whitelisted) and produce a tool_result block.

        Server-side tools (web_search, web_fetch) are executed by Anthropic;
        we should never see them as tool_use blocks needing local execution.
        If we do, it's a model error — refuse it.
        """
        results = []
        for block in content_blocks:
            block_type = getattr(block, "type", None)
            if block_type != "tool_use":
                continue

            tool_name = block.name

            # Defense layer (b): re-check whitelist
            if tool_name not in self.allowed_tools:
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "is_error": True,
                    "content": (
                        f"Tool '{tool_name}' is not in agent {self.name}'s "
                        f"whitelist {self.allowed_tools}. Refused."
                    ),
                })
                telemetry.tool_calls.append({
                    "tool": tool_name, "ok": False, "reason": "not_whitelisted"
                })
                continue

            try:
                tool = get_tool(tool_name)
            except KeyError:
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "is_error": True,
                    "content": f"Tool '{tool_name}' is not registered.",
                })
                telemetry.tool_calls.append({
                    "tool": tool_name, "ok": False, "reason": "not_registered"
                })
                continue

            # Server-side tools should not produce tool_use blocks for us to
            # execute — Anthropic handles them transparently. If we get one,
            # surface as error rather than silently ignoring.
            if tool.is_server_side():
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "is_error": True,
                    "content": (
                        f"Tool '{tool_name}' is server-side and should be "
                        "executed by Anthropic, not by the local runtime."
                    ),
                })
                telemetry.tool_calls.append({
                    "tool": tool_name, "ok": False, "reason": "server_side_routing_error"
                })
                continue

            # Execute the client-side tool.
            try:
                output = tool.execute(block.input)
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": output,
                })
                telemetry.tool_calls.append({
                    "tool": tool_name, "ok": True, "input_keys": list(block.input.keys()),
                })
            except Exception as e:
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "is_error": True,
                    "content": f"Tool '{tool_name}' raised: {e}",
                })
                telemetry.tool_calls.append({
                    "tool": tool_name, "ok": False, "reason": f"exception: {e}"
                })

        return results

    # -----------------------------------------------------------------------
    # Whitelist resolution — defense layer (a)
    # -----------------------------------------------------------------------
    def _resolve_tools(self) -> list[Tool]:
        """Look up each whitelisted tool name. Tools NOT in allowed_tools are
        never sent to the API — the model cannot call what it cannot see."""
        return [get_tool(name) for name in self.allowed_tools]

    def _compose_system_prompt(self) -> str:
        """System prompt + JSON schema instruction. Adds tool guidance only
        if the agent has tools."""
        base = self.system_prompt + (
            "\n\nIMPORTANT: when you have completed your task, respond with a "
            "single JSON object that conforms to this schema:\n"
            + json.dumps(self.output_schema.model_json_schema(), indent=2)
        )
        if self.allowed_tools:
            base += (
                f"\n\nYou have access to the following tools: "
                f"{', '.join(self.allowed_tools)}. Use them as needed. "
                "Once you have gathered enough information, return the final "
                "JSON object — do not call additional tools after deciding "
                "you are done."
            )
        return base

    # -----------------------------------------------------------------------
    # Hooks for subclasses
    # -----------------------------------------------------------------------
    def _compose_user_prompt(self, input_payload: dict) -> str:
        return (
            "Here is the input for your task:\n\n"
            + json.dumps(input_payload, indent=2, ensure_ascii=False)
        )

    def _fixture_response(self, run_id: str) -> BaseModel:
        raise NotImplementedError(
            f"{self.name} has no fixture. Run with ANTHROPIC_API_KEY or "
            f"add a fixture in fixtures/{run_id}/{self.name}.json"
        )

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------
    @staticmethod
    def _extract_text(content_blocks: list) -> str:
        for block in content_blocks:
            if getattr(block, "type", None) == "text":
                return block.text
        raise ValueError("No text block found in final response.")

    @staticmethod
    def _strip_code_fence(text: str) -> str:
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text.rsplit("```", 1)[0]
        return text.strip()
