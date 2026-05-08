"""
Base Agent class.

A real agent in this system has:
  1. Its own system prompt
  2. Its own tool subset (whitelist)
  3. Its own model choice (Sonnet / Haiku)
  4. Its own context — does not see other agents' raw context
  5. Returns a typed Pydantic message, not free text

This class is intentionally thin. The `runtime/orchestrator.py` is what makes
the agents collaborate. Agents themselves do not call each other.
"""

from __future__ import annotations
import json
import os
import time
from dataclasses import dataclass
from typing import Any, Type, TypeVar
from pydantic import BaseModel

# Anthropic SDK is the only LLM dependency. We do NOT use a framework like
# LangGraph / CrewAI / AutoGen — the orchestration is custom Python so the
# judges can read every line of the agent loop.
try:
    from anthropic import Anthropic
except ImportError:  # allow tests to import without the SDK
    Anthropic = None  # type: ignore

T = TypeVar("T", bound=BaseModel)


@dataclass
class AgentConfig:
    name: str
    model: str = "claude-sonnet-4-5"
    max_tokens: int = 4096
    temperature: float = 0.4


class Agent:
    """Base class. Subclass and override `system_prompt` and `output_schema`."""

    name: str = "agent"
    model: str = "claude-sonnet-4-5"
    output_schema: Type[BaseModel]
    system_prompt: str = ""

    def __init__(self, client: Any | None = None, dry_run: bool = False):
        # dry_run lets the system run from fixtures without API keys — useful
        # for hackathon judges who want to inspect the system without paying
        # for inference.
        self.dry_run = dry_run
        if not dry_run and client is None and Anthropic is not None:
            client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.client = client

    # -----------------------------------------------------------------------
    # The single public API: run(input_payload) -> typed_output
    # -----------------------------------------------------------------------
    def run(self, input_payload: dict | BaseModel, run_id: str) -> tuple[BaseModel, dict]:
        """
        Run this agent on the given input payload.

        Returns:
            (typed_output, telemetry_dict)
        """
        if isinstance(input_payload, BaseModel):
            input_payload = input_payload.model_dump(mode="json")

        if self.dry_run:
            return self._fixture_response(run_id), {
                "tokens_in": 0,
                "tokens_out": 0,
                "ms": 0,
                "fixture": True,
            }

        prompt = self._compose_user_prompt(input_payload)

        t0 = time.time()
        # We use the structured output approach: ask the model to return JSON
        # that conforms to our Pydantic schema, then validate.
        # This is what makes inter-agent messages reliable — bad output gets
        # rejected before it ever reaches the next agent.
        response = self.client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=self.system_prompt
            + "\n\nIMPORTANT: respond with a single JSON object that conforms "
            + "to this schema:\n"
            + json.dumps(self.output_schema.model_json_schema(), indent=2),
            messages=[{"role": "user", "content": prompt}],
        )
        ms = int((time.time() - t0) * 1000)

        text = response.content[0].text
        text = self._strip_code_fence(text)
        parsed = self.output_schema.model_validate_json(text)

        return parsed, {
            "tokens_in": response.usage.input_tokens,
            "tokens_out": response.usage.output_tokens,
            "ms": ms,
            "fixture": False,
        }

    # -----------------------------------------------------------------------
    # Hooks subclasses override
    # -----------------------------------------------------------------------
    def _compose_user_prompt(self, input_payload: dict) -> str:
        """Default: just dump the payload as JSON."""
        return (
            "Here is the input for your task:\n\n"
            + json.dumps(input_payload, indent=2, ensure_ascii=False)
        )

    def _fixture_response(self, run_id: str) -> BaseModel:
        """Subclasses may override to return canned data for offline runs."""
        raise NotImplementedError(
            f"{self.name} has no fixture. Run with ANTHROPIC_API_KEY or "
            f"add a fixture in fixtures/{run_id}/{self.name}.json"
        )

    # -----------------------------------------------------------------------
    @staticmethod
    def _strip_code_fence(text: str) -> str:
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text.rsplit("```", 1)[0]
        return text.strip()
