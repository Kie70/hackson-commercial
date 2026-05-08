"""
CLI entry point for the multi-agent research pipeline.

Usage:
    python run.py --topic "..." --run-id <slug>
    python run.py --replay aia-hk-fund-2026   # uses fixtures, no API key
"""

import argparse
import sys
from pathlib import Path

# Allow running this file as a script
sys.path.insert(0, str(Path(__file__).parent))

from runtime import Orchestrator


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", help="Research topic")
    ap.add_argument("--run-id", help="Slug for the run", default="adhoc")
    ap.add_argument("--user-goal", default="", help="Stated user goal")
    ap.add_argument("--constraints", default="", help="Stated constraints")
    ap.add_argument("--duration-min", type=int, default=17)
    ap.add_argument("--language", default="mixed Chinese/English")
    ap.add_argument(
        "--replay",
        help="Replay a fixture run-id without API calls (for demo / judging)",
    )
    args = ap.parse_args()

    if args.replay:
        run_id = args.replay
        topic = "(replay from fixture)"
        dry = True
    else:
        if not args.topic:
            ap.error("--topic is required unless --replay is set")
        run_id = args.run_id
        topic = args.topic
        dry = False

    print(f"\n=== Multi-agent research pipeline ===")
    print(f"Run ID: {run_id}")
    print(f"Mode:   {'replay (fixture)' if dry else 'live (Anthropic API)'}\n")

    orch = Orchestrator(run_id=run_id, dry_run=dry)
    result = orch.run(
        topic=topic,
        user_goal=args.user_goal,
        constraints=args.constraints,
        duration_min=args.duration_min,
        language=args.language,
    )

    print("\n=== Done ===")
    for k, v in result.items():
        print(f"  {k:18s} {v}")


if __name__ == "__main__":
    main()
