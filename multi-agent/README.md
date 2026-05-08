# CaseForge Multi-Agent Workflow Engine

A five-agent workflow engine built around a concrete campus use case: helping university business-competition teams move from a vague case prompt to a structured first-round pitch pack.

The defining feature is an **adversarial Skeptic agent** that red-teams the Analyst's findings and triggers revision rounds before the Editor publishes anything. The output is not only analysis text, but a deck outline, speech script, and replayable transcript that can back a real student-team workflow.

---

## What's actually multi-agent here?

Most "multi-agent" systems are sequential prompts — A → B → C → done. They look like collaboration on a diagram but operationally they're chained text. This system is multi-agent because:

1. **Each agent is an independent Python object** with its own system prompt, tool whitelist, and context. They do not share a prompt; they do not roleplay; they each get their own Anthropic API call.
2. **Inter-agent messages are typed Pydantic schemas**, not free text. Failed validation rejects the message before it reaches the next agent.
3. **The Skeptic can disagree with the Analyst.** The Orchestrator routes findings back for revision. Two rounds maximum to prevent ping-pong.
4. **The Orchestrator is plain Python, not a framework.** ~200 lines in `runtime/orchestrator.py`. No LangGraph, no CrewAI, no AutoGen. Read it top-to-bottom.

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
   └─────────┘      └─────────┘       └────┬────┘    │
                                           │         │
                                      ┌────▼─────┐   │
                                      │ Skeptic  │ ──┘ if material issues
                                      │ red-team │
                                      └────┬─────┘
                                           │ verdict=pass
                                      ┌────▼────┐
                                      │ Editor  │ → deck.pptx
                                      └─────────┘   speech.docx
                                                    report.md
```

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

Note rows 7–12: that's the adversarial loop. The Skeptic says "revise", the Analyst rewrites, the Skeptic re-reviews, this time it passes. This is the actual recorded run, not a demo.

## Live mode (with API key)

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python run.py \
  --topic "Your research topic here" \
  --run-id my-first-run \
  --user-goal "What you're trying to figure out" \
  --constraints "Any constraints to respect"
```

This makes real Claude API calls for each agent. Cost is ~$0.20–$1.00 per run depending on topic complexity.

---

## Repository layout

```
multi-agent-research/
├── agents/
│   ├── base.py             # Agent base class — typed I/O, dry_run support
│   ├── scoper.py           # Stage 1
│   ├── sourcer.py          # Stage 2
│   ├── analyst.py          # Stage 3 (can be invoked twice for revisions)
│   ├── skeptic.py          # Red team
│   └── editor.py           # Stage 5 (assembly)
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
│   └── test_pipeline.py    # 6 contract tests proving the multi-agent claims
├── run.py                  # CLI entry point
└── requirements.txt
```

---

## Tests prove the multi-agent claims

```bash
python tests/test_pipeline.py
```

The six tests (each one a single function in the file):

1. **Each agent is an independent Python object** — different system prompts, separate instances.
2. **Inter-agent payloads validate as Pydantic schemas** — not free text.
3. **The Skeptic→Analyst loop fires** — checks that critique with verdict=revise triggers a second analyst run.
4. **Revised findings concretely address the Skeptic's items** — checks that v2 of the findings differs from v1 in the way the Skeptic asked for.
5. **MAX_REVISIONS terminates the loop** — confirms the loop is bounded.
6. **The transcript serializes cleanly** — confirms the output is replayable.

---

## The showcase case

The first published run is **AIA HK Treasure Master Plus 2 — 5-year fund portfolio**. It is framed as a competition-style prompt, close to the kind of material a student team would need to turn into a defendable deck. The system produced:

- A 9-slide presentation deck (`deck.pptx`)
- A 9-paragraph speech (`speech.docx`)
- A published research note in markdown (`report.md`)
- The full agent transcript (`transcript.json`)

The Skeptic caught two genuine material issues in the Analyst's first draft:

- **F4**: drawdown claim presented with `confidence=medium` was used to support a hard-threshold conclusion (constraint satisfied). Skeptic demanded the conclusion either be hedged or backed by stronger evidence.
- **F5**: geographic exposure claim with `confidence=low` was used to support a sharp threshold ("no region exceeds 35%"). Skeptic demanded the threshold be widened or the claim be moved to "uncertain".

The Analyst's revised findings address both. The published report on the website explicitly notes which sections changed because of the Skeptic's review. **This is the value the multi-agent design adds**: a real second opinion before publication.

The full transcript is replayable on the website at `/replay/aia-hk-fund-2026`.

---

## Why no agent framework

LangGraph, CrewAI, and AutoGen all add hundreds of lines of abstraction over what is fundamentally a small loop. The trade-off:

- **With a framework**: you get plug-and-play tools, a community to crib from, and a hidden state graph that makes debugging hard.
- **Without a framework**: you read every byte of the orchestration. A judge can audit the multi-agent claim by reading 200 lines.

For a hackathon entry where the value-add is the *design* of the agent collaboration, framework code obscures the design. We chose plain Python.

---

## What this is not

- **Not autonomous.** Agents do not call each other; the Orchestrator is the only one routing work.
- **Not a chatbot.** No human-in-the-loop dialog mid-run. The user provides a topic; the system runs to completion or terminates at MAX_REVISIONS.
- **Not real-time.** Each run takes ~30 seconds in fixture mode and ~3 minutes in live mode. This is research, not a live assistant.
- **Not a tool benchmark.** The fixture mode lets us run without API keys precisely because the design — not the model — is what's being demonstrated.

---

## Source code & showcase

- **Repo**: this directory.
- **Showcase site**: deploy the sibling `research-studio/` app as the presentation layer.
- **Replay viewer**: the showcase site exposes the transcript at `/replay/aia-hk-fund-2026`.

---

## License

MIT.
