"""
Renderer — deterministic file generation from EditorOutput.

The LLM produces a structured outline; this code turns it into actual
.pptx, .docx, and .md files. Keeping rendering deterministic means we don't
ask the LLM to emit valid Office XML, which is unreliable.
"""

from __future__ import annotations
from pathlib import Path

from agents import EditorOutput
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from docx import Document
from docx.shared import Pt as DocxPt, RGBColor as DocxRGB

ACCENT = RGBColor(0x1F, 0x4E, 0x79)
INK = RGBColor(0x22, 0x22, 0x22)
WARM = RGBColor(0xC5, 0x5A, 0x11)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def render_all(editor_out: EditorOutput, out_dir: Path, run_id: str) -> dict:
    """Render deck + speech + report. Return paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    deck_path = out_dir / "deck.pptx"
    speech_path = out_dir / "speech.docx"
    report_path = out_dir / "report.md"

    _render_deck(editor_out, deck_path)
    _render_speech(editor_out, speech_path)
    report_path.write_text(editor_out.report_markdown, encoding="utf-8")

    return {
        "deck_path": str(deck_path),
        "speech_path": str(speech_path),
        "report_md_path": str(report_path),
    }


# ---------------------------------------------------------------------------
def _render_deck(editor_out: EditorOutput, path: Path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    for slide_def in editor_out.deck_outline:
        slide = prs.slides.add_slide(prs.slide_layouts[6])

        # Top accent bar
        bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0),
            Inches(13.333), Inches(0.18),
        )
        bar.fill.solid(); bar.fill.fore_color.rgb = ACCENT
        bar.line.fill.background()

        # Eyebrow
        if slide_def.eyebrow:
            tx = slide.shapes.add_textbox(
                Inches(0.6), Inches(0.32), Inches(12), Inches(0.3)
            )
            p = tx.text_frame.paragraphs[0]
            r = p.add_run(); r.text = slide_def.eyebrow
            r.font.size = Pt(11); r.font.bold = True
            r.font.color.rgb = WARM

        # Title
        tx = slide.shapes.add_textbox(
            Inches(0.6),
            Inches(0.62) if slide_def.eyebrow else Inches(0.5),
            Inches(12), Inches(0.7),
        )
        p = tx.text_frame.paragraphs[0]
        r = p.add_run(); r.text = slide_def.title
        r.font.size = Pt(26); r.font.bold = True
        r.font.color.rgb = ACCENT

        # Body bullets
        if slide_def.body_bullets:
            box = slide.shapes.add_textbox(
                Inches(0.6), Inches(1.7), Inches(12), Inches(5.3),
            )
            tf = box.text_frame; tf.word_wrap = True
            for i, bullet in enumerate(slide_def.body_bullets):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.line_spacing = 1.4
                m = p.add_run(); m.text = "▸  "
                m.font.size = Pt(15); m.font.bold = True
                m.font.color.rgb = ACCENT
                t = p.add_run(); t.text = bullet
                t.font.size = Pt(15); t.font.color.rgb = INK

        # Page number
        tx = slide.shapes.add_textbox(
            Inches(12.5), Inches(7.15), Inches(0.5), Inches(0.25)
        )
        p = tx.text_frame.paragraphs[0]; p.alignment = PP_ALIGN.RIGHT
        r = p.add_run(); r.text = str(slide_def.slide_num)
        r.font.size = Pt(9); r.font.color.rgb = INK

        # Speaker notes
        if slide_def.speaker_notes:
            slide.notes_slide.notes_text_frame.text = slide_def.speaker_notes

    prs.save(str(path))


# ---------------------------------------------------------------------------
def _render_speech(editor_out: EditorOutput, path: Path):
    doc = Document()
    for para in editor_out.speech_paragraphs:
        p = doc.add_paragraph(para)
        p.paragraph_format.line_spacing = 1.5
    doc.save(str(path))
