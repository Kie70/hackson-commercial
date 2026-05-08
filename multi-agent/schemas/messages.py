"""
Inter-agent message schemas.

Every message between agents is validated against one of these schemas.
This is what makes the system actually multi-agent rather than chained
free-text prompts: each handoff is a typed contract.
"""

from __future__ import annotations
from datetime import datetime
from enum import Enum
from typing import Literal
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Run-level identifiers
# ---------------------------------------------------------------------------
class AgentName(str, Enum):
    ORCHESTRATOR = "orchestrator"
    SCOPER = "scoper"
    SOURCER = "sourcer"
    ANALYST = "analyst"
    SKEPTIC = "skeptic"
    EDITOR = "editor"


class MessageKind(str, Enum):
    PLAN = "plan"                  # orchestrator → next agent
    DELIVERABLE = "deliverable"    # specialist → orchestrator
    CRITIQUE = "critique"          # skeptic → orchestrator
    REVISION = "revision"          # orchestrator → analyst (after critique)
    FINAL = "final"                # editor → user


# ---------------------------------------------------------------------------
# Stage-1 outputs: research brief
# ---------------------------------------------------------------------------
class SubQuestion(BaseModel):
    id: str
    text: str
    rationale: str


class DataNeed(BaseModel):
    what: str
    suggested_source: Literal["perplexity", "finance_mcp", "web_fetch", "manual"]
    why: str


class ResearchBrief(BaseModel):
    """Produced by Scoper. Consumed by Sourcer."""
    topic: str
    core_question: str
    sub_questions: list[SubQuestion]
    hypothesis: str
    data_needs: list[DataNeed]
    success_criteria: list[str]
    out_of_scope: list[str]
    known_pitfalls: list[str]


# ---------------------------------------------------------------------------
# Stage-2 outputs: data dossier
# ---------------------------------------------------------------------------
class SourceRecord(BaseModel):
    fetched_at: datetime
    tool: str
    query: str
    purpose: str
    key_facts: list[str]
    raw_excerpt: str | None = None


class Dataset(BaseModel):
    name: str
    description: str
    rows: int
    columns: list[str]
    notes: str


class DataDossier(BaseModel):
    """Produced by Sourcer. Consumed by Analyst."""
    sources: list[SourceRecord]
    datasets: list[Dataset]
    coverage_gaps: list[str] = Field(
        default_factory=list,
        description="Things the brief asked for that could not be obtained.",
    )


# ---------------------------------------------------------------------------
# Stage-3 outputs: findings
# ---------------------------------------------------------------------------
class Finding(BaseModel):
    id: str
    claim: str
    evidence: list[str]
    confidence: Literal["high", "medium", "low"]
    chart_ref: str | None = None


class Findings(BaseModel):
    """Produced by Analyst. Consumed by Skeptic and Editor."""
    what_data_says: list[Finding]
    what_it_means: list[str]
    what_uncertain: list[str]
    figures: list[str] = Field(default_factory=list, description="Filenames")


# ---------------------------------------------------------------------------
# Skeptic output
# ---------------------------------------------------------------------------
class CritiqueItem(BaseModel):
    severity: Literal["material", "minor", "nitpick"]
    targeted_finding_id: str | None = None
    issue: str
    suggested_fix: str


class Critique(BaseModel):
    """Produced by Skeptic. Consumed by Orchestrator."""
    items: list[CritiqueItem]
    verdict: Literal["pass", "revise"]
    rationale: str


# ---------------------------------------------------------------------------
# Final deliverables
# ---------------------------------------------------------------------------
class Deliverables(BaseModel):
    """Produced by Editor."""
    deck_path: str
    speech_path: str
    report_md_path: str


# ---------------------------------------------------------------------------
# The transcript event — what the website plays back
# ---------------------------------------------------------------------------
class TranscriptEvent(BaseModel):
    seq: int
    timestamp: datetime
    from_agent: AgentName
    to_agent: AgentName
    kind: MessageKind
    summary: str = Field(description="One-line for UI")
    payload: dict = Field(description="The actual message content")
    duration_ms: int | None = None
    token_usage: dict | None = None
