"""python -m llm run | report. Needs GROQ_API_KEY for `run`, except with --dry-run."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence

from llm.agent import (
    FOLDER, GOALS, RESULTS_FILE, _save, first_message, format_summary, games, play_all, summarise)
from llm.groq import MODEL, GroqAgent, GroqError, Pause
from rewardrounds.learner import HOUR_LIMIT


def run(args: argparse.Namespace) -> int:
    """Play until everything is finished or the limit is reached."""
    if args.dry_run:
        case, goal = next(games())
        count = len(list(games()))
        print(f"{first_message(case, goal)}\n\n(The other prompt ends with: "
              f"{GOALS['highest_score']})\n\n{count} games, at most {count * HOUR_LIMIT} "
              "requests in total, plus any retries. Nothing was sent.")
        return 0
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        print("error: GROQ_API_KEY is not set in this terminal", file=sys.stderr)
        return 2
    try:
        agent = GroqAgent(key, args.model, args.max_requests)
        play_all(agent, say=lambda text: print(text, flush=True))
        print("All games are finished. Now run: python -m llm report")
    except (Pause, KeyboardInterrupt) as stop:
        print(f"\nPaused: {str(stop) or 'stopped by you'}.\nProgress is saved in {FOLDER}. "
              "Run the same command later to continue.")
    except (GroqError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


def report(args: argparse.Namespace) -> int:
    """Grade the saved games. Uses no network."""
    try:
        summary = summarise()
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if summary["games_finished"]:
        _save(RESULTS_FILE, summary)
    print(format_summary(summary))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command."""
    parser = argparse.ArgumentParser(prog="llm", description="An AI model as the agent.")
    commands = parser.add_subparsers(dest="command", required=True)
    play = commands.add_parser("run", help="play, and continue where the last run stopped")
    play.add_argument("--model", default=MODEL)
    play.add_argument("--max-requests", type=int, default=95, help="for this run (default 95)")
    play.add_argument("--dry-run", action="store_true", help="show the prompt, send nothing")
    play.set_defaults(run=run)
    commands.add_parser("report", help="grade the saved games").set_defaults(run=report)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
