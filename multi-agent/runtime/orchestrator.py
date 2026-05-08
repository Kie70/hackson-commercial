"""
Orchestrator.

This is what makes the system multi-agent rather than a chain of prompts.
The orchestrator:

  1. Decides which agent runs next based on what just happened.
  2. Translates between agents' typed outputs and the next agent's typed
     inputs. (Agents do not pass messages directly.)
  3. Manages the Analyst ⇄ Skeptic revision loop, including terminating it
     when MAX_REVISIONS is hit.
  4. Records every event to a transcript that the website can replay.

We deliberately keep this in plain Python rather than using a framework like
LangGraph or AutoGen. The whole orchestration is ~150 lines and a hackathon
judge can read it top-to-bottom and verify the agents really do collaborate.
"""

from __future__ import annotations
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from agents import Scoper, Sourcer, Analyst, Skeptic, Editor
from schemas import (
    AgentName,
    MessageKind,
    ResearchBrief,
    DataDossier,
    Findings,
    Critique,
    TranscriptEvent,
)


MAX_REVISIONS = 2


class Orchestrator:
    """The control plane. Single instance per research run."""

    def __init__(self, run_id: str, dry_run: bool = False, output_dir: Path | None = None):
        self.run_id = run_id
        self.dry_run = dry_run
        self.output_dir = output_dir or Path(f"./runs/{run_id}")
        self.output_dir.mkdir(parents=True, exist_ok=True)

        # Each agent is its own object — separate instances, separate context
        self.scoper = Scoper(dry_run=dry_run)
        self.sourcer = Sourcer(dry_run=dry_run)
        self.analyst = Analyst(dry_run=dry_run)
        self.skeptic = Skeptic(dry_run=dry_run)
        self.editor = Editor(dry_run=dry_run)

        self.transcript: list[TranscriptEvent] = []
        self._seq = 0

    # -----------------------------------------------------------------------
    # Main entry point
    # -----------------------------------------------------------------------
    def run(
        self,
        topic: str,
        user_goal: str = "",
        constraints: str = "",
        duration_min: int = 17,
        language: str = "mixed Chinese/English",
    ) -> dict:
        """Execute the full pipeline and return final deliverables paths."""

        # ---------- Stage 1: Scope ----------
        self._record(
            AgentName.ORCHESTRATOR, AgentName.SCOPER, MessageKind.PLAN,
            f"Scope the topic: {topic}",
            {"topic": topic, "user_goal": user_goal, "constraints": constraints},
        )
        brief, telemetry = self.scoper.run(
            {"topic": topic, "user_goal": user_goal, "constraints": constraints},
            run_id=self.run_id,
        )
        self._record(
            AgentName.SCOPER, AgentName.ORCHESTRATOR, MessageKind.DELIVERABLE,
            f"Brief produced — {len(brief.sub_questions)} sub-questions, "
            f"{len(brief.data_needs)} data needs",
            brief.model_dump(mode="json"),
            telemetry=telemetry,
        )

        # ---------- Stage 2: Source ----------
        self._record(
            AgentName.ORCHESTRATOR, AgentName.SOURCER, MessageKind.PLAN,
            "Gather data per the brief's data_needs",
            brief.model_dump(mode="json"),
        )
        dossier, telemetry = self.sourcer.run(brief, run_id=self.run_id)
        self._record(
            AgentName.SOURCER, AgentName.ORCHESTRATOR, MessageKind.DELIVERABLE,
            f"Dossier: {len(dossier.sources)} sources, "
            f"{len(dossier.datasets)} datasets, "
            f"{len(dossier.coverage_gaps)} gaps",
            dossier.model_dump(mode="json"),
            telemetry=telemetry,
        )

        # ---------- Stages 3 + 4: Analyze ⇄ Critique loop ----------
        findings = self._analyze_critique_loop(brief, dossier)

        # ---------- Stage 5: Edit ----------
        self._record(
            AgentName.ORCHESTRATOR, AgentName.EDITOR, MessageKind.PLAN,
            "Findings approved — produce deliverables",
            {
                "brief": brief.model_dump(mode="json"),
                "findings": findings.model_dump(mode="json"),
                "duration_min": duration_min,
                "language": language,
            },
        )
        editor_out, telemetry = self.editor.run(
            {
                "brief": brief.model_dump(mode="json"),
                "findings": findings.model_dump(mode="json"),
                "duration_min": duration_min,
                "language": language,
            },
            run_id=self.run_id,
        )
        self._record(
            AgentName.EDITOR, AgentName.ORCHESTRATOR, MessageKind.FINAL,
            f"Deck outline: {len(editor_out.deck_outline)} slides, "
            f"speech: {len(editor_out.speech_paragraphs)} paragraphs",
            editor_out.model_dump(mode="json"),
            telemetry=telemetry,
        )

        # Render actual files (deterministic code, not LLM)
        from runtime.renderer import render_all
        artifacts = render_all(editor_out, self.output_dir, self.run_id)

        # Persist transcript
        self._save_transcript()

        return {
            "run_id": self.run_id,
            "transcript_path": str(self.output_dir / "transcript.json"),
            **artifacts,
        }

    # -----------------------------------------------------------------------
    # The Analyst ⇄ Skeptic loop — the crux of the multi-agent claim
    # -----------------------------------------------------------------------
    def _analyze_critique_loop(self, brief: ResearchBrief, dossier: DataDossier) -> Findings:
        """
        Analyst writes Findings. Skeptic critiques. If revise: analyst
        revises, skeptic re-critiques. After MAX_REVISIONS the orchestrator
        force-accepts to prevent infinite ping-pong.
        """
        # First pass
        self._record(
            AgentName.ORCHESTRATOR, AgentName.ANALYST, MessageKind.PLAN,
            "Initial analysis pass",
            None,
        )
        findings, telemetry = self.analyst.run(
            {
                "brief": brief.model_dump(mode="json"),
                "dossier": dossier.model_dump(mode="json"),
                "critique": None,
            },
            run_id=self.run_id,
        )
        self._record(
            AgentName.ANALYST, AgentName.ORCHESTRATOR, MessageKind.DELIVERABLE,
            f"Findings v1 — {len(findings.what_data_says)} claims, "
            f"{len(findings.what_uncertain)} open questions",
            findings.model_dump(mode="json"),
            telemetry=telemetry,
        )

        # Critique loop
        for revision_round in range(1, MAX_REVISIONS + 1):
            self._record(
                AgentName.ORCHESTRATOR, AgentName.SKEPTIC, MessageKind.PLAN,
                f"Critique round {revision_round}",
                None,
            )
            critique, telemetry = self.skeptic.run(
                {
                    "findings": findings.model_dump(mode="json"),
                    "round": revision_round,
                },
                run_id=self.run_id,
            )
            self._record(
                AgentName.SKEPTIC, AgentName.ORCHESTRATOR, MessageKind.CRITIQUE,
                f"Verdict: {critique.verdict} — "
                f"{len([i for i in critique.items if i.severity == 'material'])} material",
                critique.model_dump(mode="json"),
                telemetry=telemetry,
            )

            if critique.verdict == "pass":
                return findings

            # Revision needed — but not if we're past the limit
            if revision_round >= MAX_REVISIONS:
                self._record(
                    AgentName.ORCHESTRATOR, AgentName.ORCHESTRATOR, MessageKind.PLAN,
                    f"Hit MAX_REVISIONS={MAX_REVISIONS}; force-accepting findings",
                    {"reason": "loop_termination"},
                )
                return findings

            # Send back to analyst
            self._record(
                AgentName.ORCHESTRATOR, AgentName.ANALYST, MessageKind.REVISION,
                f"Revise findings per critique (round {revision_round + 1})",
                None,
            )
            findings, telemetry = self.analyst.run(
                {
                    "brief": brief.model_dump(mode="json"),
                    "dossier": dossier.model_dump(mode="json"),
                    "previous_findings": findings.model_dump(mode="json"),
                    "critique": critique.model_dump(mode="json"),
                },
                run_id=f"{self.run_id}_rev{revision_round}",
            )
            self._record(
                AgentName.ANALYST, AgentName.ORCHESTRATOR, MessageKind.DELIVERABLE,
                f"Findings v{revision_round + 1}",
                findings.model_dump(mode="json"),
                telemetry=telemetry,
            )

        return findings

    # -----------------------------------------------------------------------
    # Transcript bookkeeping
    # -----------------------------------------------------------------------
    def _record(
        self,
        from_agent: AgentName,
        to_agent: AgentName,
        kind: MessageKind,
        summary: str,
        payload: Any,
        telemetry: dict | None = None,
    ):
        self._seq += 1
        event = TranscriptEvent(
            seq=self._seq,
            timestamp=datetime.utcnow(),
            from_agent=from_agent,
            to_agent=to_agent,
            kind=kind,
            summary=summary,
            payload=payload if isinstance(payload, dict) else (payload or {}),
            duration_ms=telemetry.get("ms") if telemetry else None,
            token_usage=(
                {"in": telemetry["tokens_in"], "out": telemetry["tokens_out"]}
                if telemetry
                else None
            ),
        )
        self.transcript.append(event)
        # Optional live print for CLI users
        marker = "→" if from_agent == AgentName.ORCHESTRATOR else "◆"
        print(
            f"[{event.seq:02d}] {marker} {from_agent.value:13s} → "
            f"{to_agent.value:13s}  {kind.value:11s}  {summary}"
        )

    def _save_transcript(self):
        path = self.output_dir / "transcript.json"
        path.write_text(
            json.dumps(
                [e.model_dump(mode="json") for e in self.transcript],
                indent=2,
                ensure_ascii=False,
                default=str,
            ),
            encoding="utf-8",
        )
