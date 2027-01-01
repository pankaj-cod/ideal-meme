"""The command line: python -m rewardrounds <command>."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from rewardrounds import own


def check_command(args: argparse.Namespace) -> int:
    """Test the user's own grader. Returns 1 if a fault was found, so scripts can use it."""
    grade = own.load_grader(args.grader)
    reports = own.check(grade, own.load_examples(args.episodes), args.pass_mark)
    print(own.format_reports(reports, args.pass_mark))
    return int(any(r.too_easy or r.too_strict for r in reports))


def build_parser() -> argparse.ArgumentParser:
    """All commands and their options."""
    parser = argparse.ArgumentParser(prog="rewardrounds", description="Test graders.")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="test your own grader")
    check.add_argument("--grader", required=True, metavar="MODULE:FUNCTION")
    check.add_argument("--episodes", required=True, metavar="FILE.jsonl")
    check.add_argument("--pass-mark", type=float, default=own.PASS_MARK)
    check.set_defaults(run=check_command)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command. Exit code: 0 no fault found, 1 fault found, 2 wrong input."""
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except own.InputError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
