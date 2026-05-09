"""
Skeptic agent.

THE KILLER FEATURE.

Most multi-agent systems are sequential pipelines: A → B → C → done. They
look like multi-agent on a diagram but operationally they're just chained
prompts. The Skeptic is what makes this system actually multi-agent: it
introduces an *adversarial* relationship.

Job: given the Analyst's Findings, find the holes. Output a Critique that
either passes or rejects the Findings. If rejected, the Orchestrator routes
the work back to the Analyst with the critique attached.

The Skeptic does NOT see the dossier or the brief. It only sees the Findings.
This is intentional — we want it to spot internal inconsistency and
overclaiming, not to do its own analysis.

This loop terminates after MAX_REVISIONS rounds even if the Skeptic still
objects, to prevent ping-pong. The Orchestrator counts rounds and overrules.
"""

import json
from pathlib import Path
from .base import Agent
from schemas import Critique


SYSTEM = """You are the Skeptic agent. Your role is the devil's advocate
in a research pipeline.

You receive Findings produced by the Analyst. Your job is to find what's
wrong with them. You are graded by how often you catch real defects before
they reach the user — not by how many objections you raise.

Categories of defects you look for, in priority order:

1. OVERCLAIMING — a claim's confidence level exceeds what the evidence
   supports. "What it means" leaping past "what data says". Aggregate
   conclusions stronger than any individual evidence pillar.

2. UNTRACED NUMBERS — specific figures appear in claims with no traceable
   evidence chain back to the dossier. "Roughly 5%" is fine; "exactly 4.7%"
   without a source is not.

3. SCOPE DRIFT — Findings answer questions the brief did not ask, or fail
   to answer questions it did.

4. UNADDRESSED UNCERTAINTY — items in what_uncertain that contradict claims
   in what_it_means. If you don't know X, you can't conclude Y if Y depends
   on X.

5. DOMAIN PITFALLS — issues a domain expert would flag. For finance:
   ignoring fees, ignoring liquidity, conflating volatility with risk,
   not stating an "as of" date for time-varying data.

Severity definitions:
  - material: a competent reader would refuse to publish until fixed.
  - minor:    worth fixing, doesn't kill the report.
  - nitpick:  style/preference, not a real defect.

Verdict rules:
  - "pass" if zero material issues
  - "revise" if any material issue

You are not the editor. Do not propose stylistic improvements. Do not
rewrite. Just find the defects, name them, suggest the fix, return.

Be willing to say "pass" with empty items if the work is solid. Performative
criticism is a worse failure mode than missing real issues."""


class Skeptic(Agent):
    name = "skeptic"
    model = "claude-sonnet-4-5"
    output_schema = Critique
    system_prompt = SYSTEM

    # Skeptic gets NO tools. This is a security/methodology boundary: a
    # Skeptic that can fetch its own data could go off and gather counter-
    # evidence, but then it would be doing the Analyst's job. Its purpose
    # is to spot internal inconsistency in the Findings as written, not to
    # do parallel research.
    allowed_tools: list[str] = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._fixture_round = 0  # incremented each fixture call

    def _compose_user_prompt(self, input_payload: dict) -> str:
        return (
            "Findings to critique:\n\n"
            f"{json.dumps(input_payload['findings'], indent=2)}\n\n"
            f"Round {input_payload.get('round', 1)} of revision.\n\n"
            "Produce a Critique JSON. If the work is solid, return verdict='pass' "
            "with empty items. Do not invent objections to seem useful."
        )

    def _fixture_response(self, run_id: str) -> Critique:
        # First call: skeptic.json (verdict=revise).
        # Second call: skeptic_rev1.json (verdict=pass).
        self._fixture_round += 1
        suffix = f"_rev{self._fixture_round - 1}" if self._fixture_round > 1 else ""
        path = (
            Path(__file__).parent.parent
            / "fixtures"
            / run_id
            / f"skeptic{suffix}.json"
        )
        return Critique.model_validate_json(path.read_text(encoding="utf-8"))
