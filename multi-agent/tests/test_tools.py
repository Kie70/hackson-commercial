"""
Tests that prove the tool whitelist is enforced — at both layers.

These tests intercept the Anthropic API call with a mock client and verify:

  1. Each agent declares the right whitelist (declarative check).
  2. When making the API call, only whitelisted tools are sent (layer A).
  3. When a tool_use block for a non-whitelisted tool comes back, the runtime
     refuses to execute it (layer B).
  4. PerplexitySearch is a real client-side tool with an executable method,
     not just a string in a list.
"""

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))

from agents import (
    Scoper, Sourcer, Analyst, Skeptic, Editor,
    PerplexitySearch, WEB_SEARCH, WEB_FETCH,
    get_tool, register_tool, all_tool_names,
)
from agents.tools import ServerTool, ClientTool


# ---------------------------------------------------------------------------
# Layer 0: declarative whitelist check
# ---------------------------------------------------------------------------
def test_only_sourcer_has_tools():
    """The Sourcer is the only agent with a non-empty tool whitelist."""
    assert Scoper.allowed_tools == []
    assert Analyst.allowed_tools == []
    assert Skeptic.allowed_tools == []
    assert Editor.allowed_tools == []

    assert "web_search" in Sourcer.allowed_tools
    assert "web_fetch" in Sourcer.allowed_tools
    assert "perplexity_search" in Sourcer.allowed_tools
    print("✓ only Sourcer has tools; Scoper/Analyst/Skeptic/Editor do not")


def test_all_whitelisted_tools_exist_in_registry():
    """Every name a Sourcer whitelists must resolve to a real Tool object."""
    for name in Sourcer.allowed_tools:
        tool = get_tool(name)
        assert tool is not None
        assert tool.name == name
    print("✓ every whitelisted tool name resolves to a registered tool")


# ---------------------------------------------------------------------------
# Layer A: only whitelisted tools are sent to the API
# ---------------------------------------------------------------------------
def test_layer_a_only_whitelisted_tools_sent_to_api():
    """When Sourcer makes an API call, only its whitelisted tools appear in
    the `tools` parameter. Other registered tools must NOT be sent."""
    mock_client = MagicMock()

    # Make the mock return a final response (no tool_use) so the loop exits
    fake_response = SimpleNamespace(
        stop_reason="end_turn",
        content=[SimpleNamespace(
            type="text",
            text='{"sources": [], "datasets": [], "coverage_gaps": []}',
        )],
        usage=SimpleNamespace(input_tokens=10, output_tokens=10),
    )
    mock_client.messages.create.return_value = fake_response

    sourcer = Sourcer(client=mock_client, dry_run=False)
    sourcer.run({"topic": "test"}, run_id="layer-a-test")

    # Inspect what was sent to the API
    call_kwargs = mock_client.messages.create.call_args.kwargs
    sent_tools = call_kwargs.get("tools", [])
    sent_tool_names = {t.get("name") for t in sent_tools}

    # All whitelisted tools should be present
    assert sent_tool_names == set(Sourcer.allowed_tools), (
        f"sent {sent_tool_names}, expected {set(Sourcer.allowed_tools)}"
    )

    # And no other registered tool should leak in
    all_registered = set(all_tool_names())
    leaked = sent_tool_names - set(Sourcer.allowed_tools)
    assert not leaked, f"Tools leaked into API call: {leaked}"

    print(f"✓ Layer A: API received exactly {sent_tool_names}, nothing else")


def test_layer_a_no_tools_param_when_whitelist_empty():
    """An agent with an empty whitelist must not pass `tools` at all —
    not even an empty list. This avoids signalling tool-use intent."""
    mock_client = MagicMock()
    fake_response = SimpleNamespace(
        stop_reason="end_turn",
        content=[SimpleNamespace(
            type="text",
            text=(
                '{"core_question":"q","sub_questions":[],"hypothesis":"h",'
                '"data_needs":[],"success_criteria":[],"out_of_scope":[],'
                '"known_pitfalls":[],"topic":"t"}'
            ),
        )],
        usage=SimpleNamespace(input_tokens=10, output_tokens=10),
    )
    mock_client.messages.create.return_value = fake_response

    scoper = Scoper(client=mock_client, dry_run=False)
    scoper.run(
        {"topic": "test", "user_goal": "g", "constraints": "c"},
        run_id="layer-a-empty-test",
    )

    call_kwargs = mock_client.messages.create.call_args.kwargs
    assert "tools" not in call_kwargs, (
        "Scoper should not pass tools= at all when its whitelist is empty"
    )
    print("✓ Layer A: empty whitelist → no `tools` param at all")


# ---------------------------------------------------------------------------
# Layer B: dispatch refuses non-whitelisted tools even if model returns them
# ---------------------------------------------------------------------------
def test_layer_b_dispatch_refuses_off_whitelist_tool():
    """Even if the model somehow emits a tool_use block for a tool NOT in
    the whitelist, the dispatcher refuses it."""
    from agents.base import AgentTelemetry

    sourcer = Sourcer(client=MagicMock(), dry_run=False)
    telem = AgentTelemetry()

    # Model attempts to call a tool not in Sourcer's whitelist
    fake_blocks = [
        SimpleNamespace(
            type="tool_use",
            id="tool_use_x",
            name="finance_query_v9",  # not in whitelist, not even registered
            input={"ticker": "0700.HK"},
        )
    ]
    results = sourcer._dispatch_tool_uses(fake_blocks, telem)

    assert len(results) == 1
    assert results[0]["is_error"] is True
    assert "not in agent sourcer's whitelist" in results[0]["content"]
    assert telem.tool_calls[0]["ok"] is False
    assert telem.tool_calls[0]["reason"] == "not_whitelisted"
    print("✓ Layer B: dispatcher refuses tool_use blocks for non-whitelisted tools")


def test_layer_b_dispatch_executes_whitelisted_client_tool():
    """A tool_use block for a whitelisted client-side tool gets executed."""
    from agents.base import AgentTelemetry

    # Register a fake client tool that records its execution
    class FakeClientTool(ClientTool):
        name = "fake_recording_tool"
        description = "test"
        input_schema = {"type": "object", "properties": {"x": {"type": "string"}}}
        executed_with = None

        def execute(self, tool_input):
            FakeClientTool.executed_with = tool_input
            return "recorded"

    register_tool(FakeClientTool())

    # Make a Sourcer-like agent that whitelists it
    sourcer = Sourcer(client=MagicMock(), dry_run=False)
    sourcer.allowed_tools = ["fake_recording_tool"]
    telem = AgentTelemetry()

    fake_blocks = [SimpleNamespace(
        type="tool_use",
        id="tu_1",
        name="fake_recording_tool",
        input={"x": "hello"},
    )]
    results = sourcer._dispatch_tool_uses(fake_blocks, telem)

    assert FakeClientTool.executed_with == {"x": "hello"}
    assert results[0].get("is_error") is not True
    assert results[0]["content"] == "recorded"
    assert telem.tool_calls[0]["ok"] is True
    assert telem.tool_calls[0]["tool"] == "fake_recording_tool"
    print("✓ Layer B: whitelisted client tool gets executed")


# ---------------------------------------------------------------------------
# Tool definitions are real
# ---------------------------------------------------------------------------
def test_perplexity_search_is_executable_client_tool():
    """PerplexitySearch is a ClientTool with a real execute() method, not a stub."""
    tool = PerplexitySearch()
    assert isinstance(tool, ClientTool)
    assert tool.name == "perplexity_search"
    schema = tool.to_anthropic_definition()
    assert schema["name"] == "perplexity_search"
    assert "input_schema" in schema
    assert "query" in schema["input_schema"]["properties"]

    # Without API key, the tool should return a structured error, not crash
    import os
    backup = os.environ.pop("PERPLEXITY_API_KEY", None)
    try:
        result = tool.execute({"query": "test"})
        assert "error" in result.lower() or "PERPLEXITY_API_KEY" in result
    finally:
        if backup:
            os.environ["PERPLEXITY_API_KEY"] = backup

    print("✓ PerplexitySearch is a real ClientTool, executes, handles missing creds")


def test_web_search_and_fetch_are_server_side():
    """web_search and web_fetch are server-side (Anthropic-hosted) tools."""
    assert WEB_SEARCH.is_server_side()
    assert WEB_FETCH.is_server_side()
    # Their definitions go to Anthropic with a `type` field, not an input schema
    assert "type" in WEB_SEARCH.to_anthropic_definition()
    assert "type" in WEB_FETCH.to_anthropic_definition()
    print("✓ web_search and web_fetch declare as server-side (Anthropic-hosted)")


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print("Running tool whitelist tests...\n")
    test_only_sourcer_has_tools()
    test_all_whitelisted_tools_exist_in_registry()
    test_layer_a_only_whitelisted_tools_sent_to_api()
    test_layer_a_no_tools_param_when_whitelist_empty()
    test_layer_b_dispatch_refuses_off_whitelist_tool()
    test_layer_b_dispatch_executes_whitelisted_client_tool()
    test_perplexity_search_is_executable_client_tool()
    test_web_search_and_fetch_are_server_side()
    print("\n✓ all tool whitelist tests passed")
