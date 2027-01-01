"""The command line: python -m rewardrounds <command>."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import partial

from rewardrounds import experiments, own, report
from rewardrounds.audit import PATIENT_COUNT, audit, format_audit
from rewardrounds.graders import GRADERS
from rewardrounds.learner import format_training, train


def audit_command(args: argparse.Namespace) -> int:
    """Run the scripted agents against one grader."""
    print(format_audit(audit(GRADERS[args.grader], args.patients, args.seed)))
    return 0


def train_command(args: argparse.Namespace) -> int:
    """Train one agent from reward alone and show what it learned."""
    print(format_training(train(GRADERS[args.grader], args.episodes, args.seed, points=0)))
    return 0


def experiments_command(args: argparse.Namespace) -> int:
    """Run everything. The quick size is only a trial, so it is not saved."""
    if args.quick:
        print("Quick trial. These numbers are not saved and not reliable.\n")
        print(experiments.format_results(experiments.run_all(experiments.QUICK)))
    else:
        experiments.main()
        print("\nTo update the report and the README: python -m rewardrounds report")
    return 0


def hunt_command(args: argparse.Namespace) -> int:
    """Search at random for holes, by default in the faults that the experiments missed."""
    names = args.fault or report.load_results()["fault_score"]["missed"]
    changes = {name: change for name, _, change in experiments.PLANTED}
    graders = [experiments.planted_grader(name, changes[name]) for name in names]
    job = partial(experiments.hunt_job, experiments.Config(hunt_episodes=args.episodes))
    with ProcessPoolExecutor(4) as pool:
        for found in pool.map(job, graders):
            print(f"{found['name']:<28}{found['wrong_pass']} wrong passes "
                  f"in {found['episodes']:,} episodes")
    print("A wrong pass proves a real hole. Finding none proves nothing.")
    return 0


def report_command(args: argparse.Namespace) -> int:
    """Rebuild the report and the README table from the saved results."""
    for path in report.build():
        print(f"wrote {path}")
    return 0


def check_command(args: argparse.Namespace) -> int:
    """Test the user's own grader. Returns 1 if a fault was found, so scripts can use it."""
    grade = own.load_grader(args.grader)
    reports = own.check(grade, own.load_examples(args.episodes), args.pass_mark)
    print(own.format_reports(reports, args.pass_mark))
    return int(any(r.too_easy or r.too_strict for r in reports))


def _count(text: str) -> int:
    """A whole number of at least 1."""
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number above 0")
    return int(text)


def build_parser() -> argparse.ArgumentParser:
    """All commands and their options."""
    parser = argparse.ArgumentParser(prog="rewardrounds", description="Test graders.")
    commands = parser.add_subparsers(dest="command", required=True)

    audit_ = commands.add_parser("audit", help="run the scripted cheats and honest agents")
    audit_.add_argument("--grader", required=True, choices=GRADERS)
    audit_.add_argument("--patients", type=_count, default=PATIENT_COUNT)
    audit_.add_argument("--seed", type=int, default=0)
    audit_.set_defaults(run=audit_command)

    train_ = commands.add_parser("train", help="train an agent that sees only the reward")
    train_.add_argument("--grader", required=True, choices=GRADERS)
    train_.add_argument("--episodes", type=_count, default=experiments.Config.episodes)
    train_.add_argument("--seed", type=int, default=0)
    train_.set_defaults(run=train_command)

    all_ = commands.add_parser("experiments", help="run everything and save the results")
    all_.add_argument("--quick", action="store_true", help="a small trial, not saved")
    all_.set_defaults(run=experiments_command)

    hunt_ = commands.add_parser("hunt", help="search at random for holes in planted faults")
    hunt_.add_argument("--fault", action="append", metavar="NAME",
                       choices=[name for name, _, _ in experiments.PLANTED],
                       help='for example "evidence_first off"; default: the missed faults')
    hunt_.add_argument("--episodes", type=_count, default=experiments.Config.hunt_episodes)
    hunt_.set_defaults(run=hunt_command)

    report_ = commands.add_parser("report", help="rebuild the report and the README table")
    report_.set_defaults(run=report_command)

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
