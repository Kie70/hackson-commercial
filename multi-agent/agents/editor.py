"""
Editor agent.

Job: take the (approved) Findings and the brief and produce the final
deliverables — slide deck, speech notes, and a written report.

The Editor is the only agent that produces user-facing artifacts. It does
not analyze, does not gather data, does not critique. It is a writing and
formatting engine.

Notably, the actual file generation (python-pptx, python-docx) is performed
by deterministic code, not by the LLM. The Editor's role is to produce the
*structured outline* of each deliverable; a code function then renders it.
This is more reliable than asking the LLM to emit valid PPTX XML.
"""

import json
from pathlib import Path
from pydantic import BaseModel
from .base import Agent


class DeckSlide(BaseModel):
    slide_num: int
    title: str
    eyebrow: str | None = None
    body_bullets: list[str]
    speaker_notes: str
    chart_ref: str | None = None


class EditorOutput(BaseModel):
    """Editor's output. Renderer turns this into actual files."""
    deck_outline: list[DeckSlide]
    speech_paragraphs: list[str]
    report_markdown: str


SYSTEM = """You are the Editor agent.

You receive the approved Findings and the original ResearchBrief. You produce
three things:

  1. deck_outline   — a list of slides, each with title/bullets/notes.
                      Total runtime should fit the user's specified
                      presentation duration. Slides should map roughly 1:1
                      to Findings; do not add slides that aren't backed by
                      a finding.

  2. speech_paragraphs — a written speech, one paragraph per slide, in the
                      target language and tone. Each paragraph should run
                      ~30-60 seconds when read aloud.

  3. report_markdown — a published-research-note style writeup. Different
                      structure from the deck (which is staccato bullets);
                      this is flowing prose for a website.

Tone calibration:
  - Deck = staccato, bullet-heavy, evidence-first
  - Speech = conversational, paced, minimal jargon
  - Report = prose, transparent about uncertainty, sources at end

You are forbidden from introducing claims not present in the Findings. If
the Findings don't say something, you don't say it. Editorial freedom
applies to phrasing and structure, not to substance."""


class Editor(Agent):
    name = "editor"
    model = "claude-sonnet-4-5"
    output_schema = EditorOutput
    system_prompt = SYSTEM

    # Editor formats; Editor does not research. No tools.
    allowed_tools: list[str] = []

    def _compose_user_prompt(self, input_payload: dict) -> str:
        return (
            "ResearchBrief:\n"
            f"{json.dumps(input_payload['brief'], indent=2, ensure_ascii=False)}\n\n"
            "Approved Findings:\n"
            f"{json.dumps(input_payload['findings'], indent=2, ensure_ascii=False)}\n\n"
            f"Target duration: {input_payload.get('duration_min', 17)} minutes\n"
            f"Target language: {input_payload.get('language', 'mixed Chinese/English')}\n\n"
            "Produce the EditorOutput JSON."
        )

    def _fixture_response(self, run_id: str) -> EditorOutput:
        path = Path(__file__).parent.parent / "fixtures" / run_id / "editor.json"
        return EditorOutput.model_validate_json(path.read_text(encoding="utf-8"))
