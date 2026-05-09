"""
Scoper agent.

Job: turn a vague topic ("Design a 5-year HK fund portfolio for a contest")
into a structured research brief with falsifiable hypothesis, sub-questions,
explicit data needs, and out-of-scope items.

This agent does NOT touch any data — it only thinks. The brief it emits is the
contract that the rest of the pipeline obeys.
"""

import json
from pathlib import Path
from .base import Agent
from schemas import ResearchBrief


SYSTEM = """You are the Scoper agent in a multi-agent research pipeline.

Your sole job is to turn a vague research topic into a precise, falsifiable
research brief. You are the *thinking* layer — you do not gather data,
you do not analyze, you do not write the deck.

Your brief is the contract that the downstream agents (Sourcer, Analyst,
Skeptic, Editor) will obey for the rest of the pipeline. A good brief makes
the rest of the work straightforward; a bad brief produces slop.

Quality bars for your output:

1. The core_question must be answerable. "What is the future of X" is bad.
   "Given persona P, what 5-fund portfolio meets constraints C over horizon H"
   is good.
2. Sub-questions must each have a clear data need. If you cannot say what
   you would look up to answer it, drop it.
3. The hypothesis must be falsifiable — written so it could be proven wrong.
4. Out_of_scope is mandatory. Without it, the Sourcer will sprawl.
5. Known_pitfalls should reflect domain knowledge, not generic warnings.

Be specific. Be opinionated. Constraints unlock good work — vague briefs
produce vague work."""


class Scoper(Agent):
    name = "scoper"
    model = "claude-sonnet-4-5"
    output_schema = ResearchBrief
    system_prompt = SYSTEM

    # Scoper is a pure thinking layer — no tools. Defense in depth: the
    # base class also defaults to [], but stating it explicitly here makes
    # the intent auditable.
    allowed_tools: list[str] = []

    def _compose_user_prompt(self, input_payload: dict) -> str:
        return (
            f"Topic: {input_payload['topic']}\n\n"
            f"User goal: {input_payload.get('user_goal', '(not specified)')}\n\n"
            f"Constraints: {input_payload.get('constraints', '(none)')}\n\n"
            "Produce a research brief in JSON conforming to the schema."
        )

    def _fixture_response(self, run_id: str) -> ResearchBrief:
        path = Path(__file__).parent.parent / "fixtures" / run_id / "scoper.json"
        return ResearchBrief.model_validate_json(path.read_text(encoding="utf-8"))
