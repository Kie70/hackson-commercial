"""
Sourcer agent.

Job: given a ResearchBrief, fetch the data each `data_need` asks for, and
log every fetch as a SourceRecord. Outputs a DataDossier.

This is the only agent that touches external tools. In production it would
call Perplexity / FinanceMCP / web_fetch. In dry-run mode it returns
fixtures.
"""

from pathlib import Path
from .base import Agent
from schemas import DataDossier


SYSTEM = """You are the Sourcer agent.

Your job: read the ResearchBrief you are given and gather the data the brief
asks for. For every fetch you make, log a SourceRecord with:
  - tool used
  - exact query issued
  - what purpose this data serves (link back to a sub_question)
  - key facts extracted
  - a short raw excerpt (for traceability)

Rules:
1. Do not fetch data the brief did not ask for. If you find tangentially
   related data, ignore it — scope discipline matters.
2. If a data_need cannot be satisfied by your tools, record it under
   coverage_gaps. Do not silently skip and do not fabricate.
3. Prefer the suggested_source from the brief. Override only if you have a
   concrete reason, and explain it.
4. For numerical / time-series data, normalize to clean datasets before
   passing on. The Analyst should not have to clean your output.

You produce a DataDossier; you do not analyze, do not draw conclusions, do
not opine on the data. That is the Analyst's job."""


class Sourcer(Agent):
    name = "sourcer"
    model = "claude-sonnet-4-5"
    output_schema = DataDossier
    system_prompt = SYSTEM

    # The Sourcer is the ONLY agent with tool access. This is enforced at
    # both the API call layer (only these tools are sent to the model) and
    # at the dispatch layer (returned tool_use blocks for any other tool
    # name are refused). See agents/base.py for the enforcement logic.
    allowed_tools = ["web_search", "web_fetch", "perplexity_search"]

    def _compose_user_prompt(self, input_payload: dict) -> str:
        return (
            "Here is the ResearchBrief from the Scoper:\n\n"
            f"{input_payload}\n\n"
            "Fetch what is needed. Produce a DataDossier in JSON conforming "
            "to the schema. Be honest about coverage gaps."
        )

    def _fixture_response(self, run_id: str) -> DataDossier:
        path = Path(__file__).parent.parent / "fixtures" / run_id / "sourcer.json"
        return DataDossier.model_validate_json(path.read_text(encoding="utf-8"))
