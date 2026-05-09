# Multi-Agent Research Pipeline

A five-agent research system that produces analyst-grade research notes (slide decks, speeches, written reports) from a topic. Built for a multi-agent hackathon.

The defining feature is an **adversarial Skeptic agent** that red-teams the Analyst's findings and triggers revision rounds before the Editor publishes anything.

---

## What's actually multi-agent here?

Most "multi-agent" systems are sequential prompts — A → B → C → done. They look like collaboration on a diagram but operationally they're chained text. This system is multi-agent because:

1. **Each agent is an independent Python object** with its own system prompt, model choice, and tool whitelist. They do not share a prompt; they do not roleplay; they each get their own Anthropic API call.
2. **Inter-agent messages are typed Pydantic schemas**, not free text. Failed validation rejects the message before it reaches the next agent.
3. **The Skeptic can disagree with the Analyst.** The Orchestrator routes findings back for revision. Two rounds maximum to prevent ping-pong.
4. **Per-agent tool whitelists are enforced at two layers** (see "Tools" below). The Sourcer can search the web; the Skeptic literally cannot, even if the model attempted to.
5. **The Orchestrator is plain Python, not a framework.** ~200 lines in `runtime/orchestrator.py`. No LangGraph, no CrewAI, no AutoGen.

```
                  ┌──────────────┐
                  │ Orchestrator │   plain Python, decides next step
                  └──────┬───────┘
        ┌────────────────┼─────────────────┐
        │                │                 │
   ┌────▼────┐      ┌────▼────┐       ┌────▼────┐
   │ Scoper  │ ───▶ │ Sourcer │  ───▶ │ Analyst │ ◀──┐
   │ topic→  │      │ brief→  │       │ dossier→│    │ revise
   │ brief   │      │ dossier │       │ findings│    │
   └─────────┘      └────┬────┘       └────┬────┘    │
   no tools          web_search           no tools   │
                     web_fetch                       │
                     perplexity                      │
                          │                          │
                                      ┌────▼─────┐   │
                                      │ Skeptic  │ ──┘ if material issues
                                      │ red-team │
                                      └────┬─────┘
                                       no tools
                                           │
                                      ┌────▼────┐
                                      │ Editor  │ → deck.pptx
                                      └─────────┘   speech.docx
                                       no tools     report.md
```

---

## Tools

The Sourcer is the only agent that can fetch external data. It has access to three tools:

| Tool | Type | Backed by |
|---|---|---|
| `web_search` | Anthropic-hosted (server-side) | Anthropic's `web_search_20250305` server tool — runs inside the API |
| `web_fetch`  | Anthropic-hosted (server-side) | Anthropic's `web_fetch_20250910` server tool |
| `perplexity_search` | Custom (client-side) | Real `PerplexitySearch` class in `agents/tools.py` that calls Perplexity Sonar; reads `PERPLEXITY_API_KEY`; returns structured error if unset |

Tool definitions and the registry are in [`agents/tools.py`](agents/tools.py). You can register additional tools (e.g. a FinanceMCP adapter, internal data APIs) via `register_tool(my_tool)` — see the bottom of that file.

The tool_use loop itself lives in [`agents/base.py`](agents/base.py) `_run_live` / `_dispatch_tool_uses`. It is a real Anthropic tool_use loop: the model emits `tool_use` blocks, we either route them to client-side tools and feed back `tool_result`, or rely on Anthropic's server-side execution for the hosted tools, and loop until the model returns a final answer.

### Whitelist enforcement (two layers)

The whitelist is enforced at **two** points so a single bug in one layer cannot break the boundary:

- **Layer A — API request filtering.** When making the API call, only the agent's whitelisted tools are placed in the `tools` parameter. The model literally cannot emit a `tool_use` block for a tool it does not see. Code: `Agent._resolve_tools()` in `agents/base.py`.
- **Layer B — dispatch validation.** When `tool_use` blocks come back, each one is re-checked against the whitelist. Anything outside the whitelist gets a `tool_result` with `is_error: true`. This catches misconfiguration and any future bypass of layer A. Code: `Agent._dispatch_tool_uses()` in `agents/base.py`.

The whitelists themselves:

| Agent | `allowed_tools` |
|---|---|
| Scoper | `[]` |
| Sourcer | `["web_search", "web_fetch", "perplexity_search"]` |
| Analyst | `[]` |
| Skeptic | `[]` |
| Editor | `[]` |

The Skeptic having zero tools is intentional. A Skeptic that can fetch its own data would do parallel research instead of reviewing what the Analyst wrote — defeating the role.

Tests proving both enforcement layers actually work are in `tests/test_tools.py`.

---

## Try it (no API key required)

```bash
git clone <this-repo>
cd multi-agent-research
pip install -r requirements.txt
python run.py --replay aia-hk-fund-2026
```

The `--replay` flag uses fixtures from a previous run. Every agent returns its recorded output. You'll see the orchestration play out in stdout and the deliverables drop into `runs/aia-hk-fund-2026/`.

You'll see lines like:

```
[01] → orchestrator  → scoper        plan         Scope the topic: ...
[02] ◆ scoper        → orchestrator  deliverable  Brief produced — 5 sub-questions, 4 data needs
...
[06] ◆ analyst       → orchestrator  deliverable  Findings v1 — 5 claims, 4 open questions
[07] → orchestrator  → skeptic       plan         Critique round 1
[08] ◆ skeptic       → orchestrator  critique     Verdict: revise — 2 material
[09] → orchestrator  → analyst       revision     Revise findings per critique (round 2)
[10] ◆ analyst       → orchestrator  deliverable  Findings v2
[11] → orchestrator  → skeptic       plan         Critique round 2
[12] ◆ skeptic       → orchestrator  critique     Verdict: pass — 0 material
```

Note rows 7–12: that's the adversarial loop. The Skeptic says "revise", the Analyst rewrites, the Skeptic re-reviews, this time it passes. This is the actual recorded run.

## Live mode (with API key)

```bash
export ANTHROPIC_API_KEY=sk-ant-...
# Optional — only the Sourcer's perplexity_search tool needs this:
export PERPLEXITY_API_KEY=pplx-...

python run.py \
  --topic "Your research topic here" \
  --run-id my-first-run \
  --user-goal "What you're trying to figure out" \
  --constraints "Any constraints to respect"
```

In live mode, each agent makes a real Anthropic API call. The Sourcer specifically runs the tool_use loop, with web_search and web_fetch executing server-side at Anthropic and perplexity_search executing locally if the key is set. Other agents make a single text-only call (no `tools` parameter is sent).

Cost is roughly $0.20–$1.00 per run depending on topic complexity.

---

## Repository layout

```
multi-agent-research/
├── agents/
│   ├── base.py             # Agent base class — tool_use loop, whitelist enforcement
│   ├── tools.py            # Tool registry — ServerTool, ClientTool, PerplexitySearch
│   ├── scoper.py           # Stage 1 (no tools)
│   ├── sourcer.py          # Stage 2 (web_search, web_fetch, perplexity_search)
│   ├── analyst.py          # Stage 3 (no tools — works from dossier only)
│   ├── skeptic.py          # Red team (no tools — works from Findings only)
│   └── editor.py           # Stage 5 (no tools — formats only)
├── schemas/
│   └── messages.py         # Pydantic schemas for every inter-agent message
├── runtime/
│   ├── orchestrator.py     # ~200 lines — read this to verify the loop
│   └── renderer.py         # Deterministic .pptx / .docx generation
├── fixtures/               # Pre-recorded agent outputs (for --replay)
│   └── aia-hk-fund-2026/
│       ├── scoper.json
│       ├── sourcer.json
│       ├── analyst.json        # v1 (with deliberate flaw)
│       ├── analyst_rev1.json   # v2 (after Skeptic critique)
│       ├── skeptic.json        # round 1: verdict=revise
│       ├── skeptic_rev1.json   # round 2: verdict=pass
│       └── editor.json
├── tests/
│   ├── test_pipeline.py    # 6 contract tests — agent independence + Skeptic loop
│   └── test_tools.py       # 8 contract tests — both whitelist enforcement layers
├── run.py                  # CLI entry point
└── requirements.txt
```

---

## Tests

```bash
python tests/test_pipeline.py    # 6 tests
python tests/test_tools.py       # 8 tests
```

`test_pipeline.py`:

1. Each agent is an independent Python object with its own system prompt.
2. Inter-agent payloads validate as Pydantic schemas.
3. The Skeptic→Analyst loop fires (verdict=revise triggers a second analyst run).
4. The revised findings concretely address the Skeptic's items.
5. `MAX_REVISIONS` terminates the loop.
6. The transcript serializes cleanly.

`test_tools.py`:

1. Only the Sourcer has tools; all other agents have empty whitelists.
2. Every whitelisted tool name resolves to a registered tool.
3. **Layer A**: when Sourcer makes an API call, only its three tools appear in the `tools` parameter — verified by intercepting the API call with a mock client.
4. **Layer A**: agents with empty whitelists do not pass a `tools` parameter at all.
5. **Layer B**: when the dispatcher receives a `tool_use` block for a non-whitelisted tool, it returns an `is_error: true` `tool_result` and records the refusal in telemetry.
6. **Layer B**: when the dispatcher receives a `tool_use` for a whitelisted client-side tool, it executes the real `execute()` method and returns the output.
7. `PerplexitySearch` is a real `ClientTool` subclass with an executable `execute()` method that handles missing credentials gracefully.
8. `web_search` and `web_fetch` correctly identify as server-side (Anthropic-hosted).

---

## The case study

The first published run is **AIA HK Treasure Master Plus 2 — 5-year fund portfolio**. A Hong Kong financial planning competition prompt. The system produced:

- A 9-slide presentation deck (`deck.pptx`)
- A 9-paragraph speech (`speech.docx`)
- A published research note in markdown (`report.md`)
- The full agent transcript (`transcript.json`)

The Skeptic caught two genuine material issues in the Analyst's first draft:

- **F4**: drawdown claim presented with `confidence=medium` was used to support a hard-threshold conclusion (constraint satisfied). Skeptic demanded the conclusion either be hedged or backed by stronger evidence.
- **F5**: geographic exposure claim with `confidence=low` was used to support a sharp threshold ("no region exceeds 35%"). Skeptic demanded the threshold be widened or the claim be moved to "uncertain".

The Analyst's revised findings address both. The published report on the website explicitly notes which sections changed because of the Skeptic's review.

The full transcript is replayable on the website at `/replay/aia-hk-fund-2026`.

---

## What this is and is not

**Is:**

- A real multi-agent system: independent agents, typed messages, an adversarial revision loop, per-agent tool whitelists enforced at two layers.
- A reproducible system: fixture mode lets reviewers verify the agent collaboration without API keys, and the live path is one env var away.
- An honest system: every README claim has a corresponding test in `tests/`.

**Is not:**

- **Not autonomous.** Agents do not call each other; the Orchestrator is the only one routing work.
- **Not a chatbot.** No human-in-the-loop dialog mid-run. The user provides a topic; the system runs to completion or terminates at MAX_REVISIONS.
- **Not real-time.** Each run takes ~30 seconds in fixture mode and ~2–4 minutes in live mode.

---

## Why no agent framework

LangGraph, CrewAI, and AutoGen all add hundreds of lines of abstraction over what is fundamentally a small loop. The trade-off:

- **With a framework**: plug-and-play tools, a community to crib from, and a hidden state graph that makes auditing hard.
- **Without a framework**: every byte of orchestration is readable. A reviewer can audit the multi-agent claim by reading 200 lines of `orchestrator.py` and 250 lines of `base.py`.

For a hackathon entry where the value-add is the *design* of the agent collaboration, framework code obscures the design.

---

## License

MIT.
