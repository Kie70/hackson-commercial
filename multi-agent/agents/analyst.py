"""
Analyst agent.

Job: read the brief + dossier, produce structured Findings.
Findings are split into three parts:
  - what_data_says   (descriptive, evidence-tagged claims)
  - what_it_means    (interpretation, explicitly hedged where data is thin)
  - what_uncertain   (named open questions)

The Analyst is the only agent that runs Python for calculations and produces
the chart files. (In a real run; in dry-run mode the charts are fixtures.)

Crucially: the Analyst can be invoked twice. The second invocation receives a
Critique from the Skeptic and is expected to revise. The orchestrator decides
whether revision is warranted.
"""

import json
from pathlib import Path
from .base import Agent
from schemas import Findings


SYSTEM = """You are the Analyst agent.

You receive:
  - The ResearchBrief (the contract)
  - The DataDossier (the evidence)
  - Optionally, a Critique from the Skeptic (only on revision rounds)

Your job is to produce Findings — not to write a deck. Your Findings must
have the structure:

  what_data_says   — descriptive claims, each tagged with evidence and
                     a confidence level. Numbers must trace back to the
                     dossier; if you can't trace it, don't claim it.
  what_it_means    — interpretation. Explicitly hedge where the data is
                     thin. It is better to say "unclear" than to confabulate.
  what_uncertain   — named open questions. The Skeptic will weaponize these
                     against you, so be honest.

Charts: when you produce a quantitative claim, name a chart_ref that should
exist in figures/. The Editor will use these refs.

Revision rounds: if you receive a Critique with verdict="revise", treat each
material item as a defect you must fix. Do not argue back; if the Skeptic is
wrong, the Orchestrator will overrule them. Your job in revision is to ship
a corrected Findings, not to debate."""


class Analyst(Agent):
    name = "analyst"
    model = "claude-sonnet-4-5"
    output_schema = Findings
    system_prompt = SYSTEM

    # Analyst works only from the dossier — does NOT re-fetch data. This is
    # a deliberate constraint: the Sourcer is the system's single point of
    # data acquisition, so claims in the Findings can be traced to a
    # SourceRecord. Giving the Analyst its own web tools would break that
    # provenance chain.
    allowed_tools: list[str] = []

    def _compose_user_prompt(self, input_payload: dict) -> str:
        is_revision = input_payload.get("critique") is not None
        if is_revision:
            return (
                "REVISION ROUND.\n\n"
                "ResearchBrief:\n"
                f"{json.dumps(input_payload['brief'], indent=2)}\n\n"
                "DataDossier:\n"
                f"{json.dumps(input_payload['dossier'], indent=2)}\n\n"
                "Your previous Findings:\n"
                f"{json.dumps(input_payload['previous_findings'], indent=2)}\n\n"
                "Skeptic's Critique:\n"
                f"{json.dumps(input_payload['critique'], indent=2)}\n\n"
                "Address every material item. Produce revised Findings JSON."
            )
        return (
            "ResearchBrief:\n"
            f"{json.dumps(input_payload['brief'], indent=2)}\n\n"
            "DataDossier:\n"
            f"{json.dumps(input_payload['dossier'], indent=2)}\n\n"
            "Produce Findings JSON conforming to the schema."
        )

    def _fixture_response(self, run_id: str) -> Findings:
        # Run IDs come in two shapes:
        #   "aia-hk-fund-2026"           → first pass     → analyst.json
        #   "aia-hk-fund-2026_rev1"      → first revision → analyst_rev1.json
        base_run_id = run_id.split("_rev")[0]
        rev_match = run_id.split("_rev")
        suffix = f"_rev{rev_match[1]}" if len(rev_match) > 1 else ""
        path = (
            Path(__file__).parent.parent
            / "fixtures"
            / base_run_id
            / f"analyst{suffix}.json"
        )
        return Findings.model_validate_json(path.read_text(encoding="utf-8"))
