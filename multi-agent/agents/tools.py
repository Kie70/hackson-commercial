"""
Tool registry for the multi-agent system.

There are two kinds of tools:

  1. Server-side tools (`ServerTool`) — Anthropic hosts the execution. We just
     declare them in the API call's `tools` array and Anthropic runs them
     and inlines the results. Examples: web_search, web_fetch.

  2. Client-side tools (`ClientTool`) — we own the execution. The model emits
     a `tool_use` block, our runtime calls the tool's `execute()` method, and
     we send back a `tool_result` block. Examples: perplexity_search,
     finance_query.

Per-agent tool whitelisting is enforced at TWO points:

  (a) When making the API call: we only include the agent's whitelisted
      tools in the `tools` parameter. The model literally cannot call a tool
      it does not see.

  (b) When the model returns tool_use blocks: we re-check that every
      requested tool is in the agent's whitelist. If a model somehow
      hallucinates a tool name not in the whitelist, the runtime refuses
      to execute it.

This is defense in depth — (a) prevents the request, (b) prevents accidental
execution if (a) is ever bypassed (e.g. by a config bug).
"""

from __future__ import annotations
import json
import os
from abc import ABC, abstractmethod
from typing import Any
from urllib import request as urlrequest
from urllib import error as urlerror


# ---------------------------------------------------------------------------
# Base tool classes
# ---------------------------------------------------------------------------
class Tool(ABC):
    """Base class. Subclass either ServerTool or ClientTool."""

    name: str
    description: str = ""

    @abstractmethod
    def to_anthropic_definition(self) -> dict:
        """Return the dict that goes into the `tools` array of the API call."""
        ...

    def is_server_side(self) -> bool:
        return False

    def execute(self, tool_input: dict) -> str:
        """Only called for client-side tools. Server-side tools are handled
        by Anthropic and never reach this method."""
        raise NotImplementedError(
            f"{self.name} is a server-side tool; it is executed by Anthropic, "
            f"not by this method."
        )


class ServerTool(Tool):
    """Anthropic-hosted tool. We declare, Anthropic executes."""

    def __init__(self, name: str, anthropic_type: str, description: str = ""):
        self.name = name
        self.anthropic_type = anthropic_type
        self.description = description

    def to_anthropic_definition(self) -> dict:
        return {"type": self.anthropic_type, "name": self.name}

    def is_server_side(self) -> bool:
        return True


class ClientTool(Tool):
    """Tool we execute locally. Subclass and implement execute()."""

    name: str
    description: str
    input_schema: dict

    def to_anthropic_definition(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


# ---------------------------------------------------------------------------
# Concrete tools
# ---------------------------------------------------------------------------

# Anthropic provides these as server-side tools. Just declare and they work.
WEB_SEARCH = ServerTool(
    name="web_search",
    anthropic_type="web_search_20250305",
    description="Search the public web for current information. Returns ranked results.",
)

WEB_FETCH = ServerTool(
    name="web_fetch",
    anthropic_type="web_fetch_20250910",
    description="Fetch the contents of a specific URL. Use after web_search to read full pages.",
)


class PerplexitySearch(ClientTool):
    """Client-side tool that calls the Perplexity Sonar API.

    Demonstrates the client-side tool pattern. If PERPLEXITY_API_KEY is not
    set in the environment, the tool returns a structured error rather than
    raising — the agent will see this in the tool_result and can decide to
    fall back to web_search.
    """

    name = "perplexity_search"
    description = (
        "Perplexity Sonar — produces synthesized answers with citations from "
        "the live web. Prefer this over web_search when you need a single "
        "well-cited synthesis rather than a list of raw search results."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The natural-language question to ask Perplexity.",
            },
            "model": {
                "type": "string",
                "enum": ["sonar", "sonar-pro"],
                "default": "sonar",
                "description": "sonar is fast and cheap; sonar-pro is slower with deeper synthesis.",
            },
        },
        "required": ["query"],
    }

    def execute(self, tool_input: dict) -> str:
        api_key = os.environ.get("PERPLEXITY_API_KEY")
        if not api_key:
            return json.dumps({
                "error": "PERPLEXITY_API_KEY not set",
                "hint": "Set the env var or fall back to web_search.",
            })

        body = json.dumps({
            "model": tool_input.get("model", "sonar"),
            "messages": [
                {"role": "user", "content": tool_input["query"]}
            ],
        }).encode("utf-8")

        req = urlrequest.Request(
            "https://api.perplexity.ai/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlrequest.urlopen(req, timeout=60) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urlerror.URLError as e:
            return json.dumps({"error": f"Perplexity request failed: {e}"})
        except Exception as e:
            return json.dumps({"error": f"Perplexity unexpected error: {e}"})

        msg = payload.get("choices", [{}])[0].get("message", {})
        return json.dumps({
            "answer": msg.get("content", ""),
            "citations": payload.get("citations", []),
        }, ensure_ascii=False)


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------
_REGISTRY: dict[str, Tool] = {
    "web_search": WEB_SEARCH,
    "web_fetch": WEB_FETCH,
    "perplexity_search": PerplexitySearch(),
}


def get_tool(name: str) -> Tool:
    """Look up a tool by name. Raises KeyError if not found."""
    return _REGISTRY[name]


def all_tool_names() -> list[str]:
    return list(_REGISTRY.keys())


def register_tool(tool: Tool) -> None:
    """Register a custom tool (e.g. FinanceMCP, internal data adapters).

    This is the integration point for adding tools at runtime. Whitelist
    enforcement applies regardless: registered tools are not automatically
    available to any agent.
    """
    _REGISTRY[tool.name] = tool
