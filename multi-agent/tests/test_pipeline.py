"""
Tests that prove the system genuinely has the multi-agent properties claimed.

Run with: python -m pytest tests/ -v
or:       python tests/test_pipeline.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from runtime import Orchestrator
from schemas import AgentName, MessageKind, ResearchBrief, Critique
from agents import Scoper, Skeptic


def test_each_agent_is_independent_instance():
    """Agents are separate Python objects, not roles in one prompt."""
    orch = Orchestrator(run_id="aia-hk-fund-2026", dry_run=True)
    assert orch.scoper is not orch.sourcer
    assert orch.analyst is not orch.skeptic
    assert orch.scoper.system_prompt != orch.skeptic.system_prompt
    print("✓ each agent is an independent instance with its own system prompt")


def test_agents_communicate_through_typed_messages():
    """Inter-agent payloads are validated Pydantic schemas, not free text."""
    scoper = Scoper(dry_run=True)
    brief, _ = scoper.run(
        {"topic": "test", "user_goal": "", "constraints": ""},
        run_id="aia-hk-fund-2026",
    )
    assert isinstance(brief, ResearchBrief)
    assert brief.core_question  # non-empty
    assert all(sq.id for sq in brief.sub_questions)
    print("✓ agents emit validated Pydantic objects, not free text")


def test_skeptic_can_reject_and_trigger_revision():
    """The Skeptic actually rejects work and the Orchestrator routes back."""
    orch = Orchestrator(run_id="aia-hk-fund-2026", dry_run=True)
    orch.run(topic="(test)")

    # Look for the revision in the transcript
    transcript = orch.transcript
    revisions = [e for e in transcript if e.kind == MessageKind.REVISION]
    deliverables_from_analyst = [
        e for e in transcript
        if e.from_agent == AgentName.ANALYST and e.kind == MessageKind.DELIVERABLE
    ]
    critiques = [e for e in transcript if e.kind == MessageKind.CRITIQUE]

    assert len(revisions) >= 1, "Skeptic never triggered a revision"
    assert len(deliverables_from_analyst) >= 2, "Analyst only ran once — no revision"
    assert len(critiques) >= 2, "Skeptic only ran once — no re-critique"

    # First critique = revise, second = pass
    assert critiques[0].payload["verdict"] == "revise"
    assert critiques[-1].payload["verdict"] == "pass"

    print("✓ Skeptic→Analyst loop fires (revise round 1, pass round 2)")


def test_analyst_v2_addresses_skeptic_issues():
    """The revised Findings differ in the way the Skeptic asked for."""
    orch = Orchestrator(run_id="aia-hk-fund-2026", dry_run=True)
    orch.run(topic="(test)")

    analyst_outputs = [
        e for e in orch.transcript
        if e.from_agent == AgentName.ANALYST and e.kind == MessageKind.DELIVERABLE
    ]
    v1, v2 = analyst_outputs[0].payload, analyst_outputs[-1].payload

    # F2 was a "minor" precision issue; v1 has 13.8M, v2 has IQR
    f2_v1 = next(f for f in v1["what_data_says"] if f["id"] == "F2")
    f2_v2 = next(f for f in v2["what_data_says"] if f["id"] == "F2")
    assert "13.8" in f2_v1["claim"]
    assert "IQR" in f2_v2["claim"] or "12M–16M" in f2_v2["claim"] or "12M-16M" in f2_v2["claim"]

    # F4 was a "material" overclaim on drawdown
    f4_v1 = next(f for f in v1["what_data_says"] if f["id"] == "F4")
    f4_v2 = next(f for f in v2["what_data_says"] if f["id"] == "F4")
    assert "satisfying the -15%" in f4_v1["claim"]
    assert "95th" in f4_v2["claim"] or "marginally breaching" in f4_v2["claim"]

    print("✓ revised Findings concretely address the Skeptic's items")


def test_max_revisions_terminates_loop():
    """Sanity check: the loop has a hard ceiling."""
    from runtime.orchestrator import MAX_REVISIONS
    assert MAX_REVISIONS >= 1
    assert MAX_REVISIONS <= 5  # not infinite
    print(f"✓ MAX_REVISIONS = {MAX_REVISIONS} (bounded)")


def test_transcript_is_replayable():
    """Transcript is JSON-serializable end-to-end."""
    import json
    orch = Orchestrator(run_id="aia-hk-fund-2026", dry_run=True)
    orch.run(topic="(test)")
    blob = json.dumps(
        [e.model_dump(mode="json") for e in orch.transcript],
        ensure_ascii=False, default=str,
    )
    rehydrated = json.loads(blob)
    assert len(rehydrated) >= 10  # we expect ~14 events
    assert all("from_agent" in e for e in rehydrated)
    print(f"✓ transcript serializes to {len(rehydrated)} events of valid JSON")


if __name__ == "__main__":
    print("Running pipeline contract tests...\n")
    test_each_agent_is_independent_instance()
    test_agents_communicate_through_typed_messages()
    test_skeptic_can_reject_and_trigger_revision()
    test_analyst_v2_addresses_skeptic_issues()
    test_max_revisions_terminates_loop()
    test_transcript_is_replayable()
    print("\n✓ all contract tests passed")
