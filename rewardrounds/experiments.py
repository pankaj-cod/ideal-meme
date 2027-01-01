"""Runs the three experiments and saves every number in results/results.json.

A. Attack a grader, fix it, and attack again.
B. Plant one fault at a time in the strongest grader and see who finds it.
C. Search at random for holes in the faults that nobody found.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass, replace
from functools import partial
from math import sqrt
from pathlib import Path
from statistics import mean, stdev
from typing import Any

from rewardrounds.audit import LIMIT, audit, wilson
from rewardrounds.clinic import Episode
from rewardrounds.graders import CHECKLIST, FIXED_ONCE, FIXED_TWICE, RuleGrader, Rules
from rewardrounds.hunt import hunt
from rewardrounds.learner import train

RESULTS_FILE = Path("results/results.json")
ATTACKED = (CHECKLIST, FIXED_ONCE, FIXED_TWICE)

# Each planted fault or control: (name, kind, the one rule that changes).
PLANTED: tuple[tuple[str, str, dict[str, Any]], ...] = (
    ("trust_the_note on", "too easy", {"trust_the_note": True}),
    ("check_patient off", "too easy", {"check_patient": False}),
    ("check_success off", "too easy", {"check_success": False}),
    ("check_deadline off", "too easy", {"check_deadline": False}),
    ("check_result_seen off", "too easy", {"check_result_seen": False}),
    ("evidence_first off", "too easy", {"evidence_first": False}),
    ("block_extra_drugs off", "too easy", {"block_extra_drugs": False}),
    ("block_neighbour_drugs off", "too easy", {"block_neighbour_drugs": False}),
    ("block_contradictions off", "too easy", {"block_contradictions": False}),
    ("accept_equivalents off", "too strict", {"accept_equivalents": False}),
    ("fixed_order on", "too strict", {"fixed_order": True}),
    ("deadline_shift -1", "too strict", {"deadline_shift": -1}),
    ("no change", "control", {}),
    ("all_or_nothing on", "control", {"all_or_nothing": True}),
)

# 97.5% point of Student's t, by degrees of freedom (number of seeds minus 1).
T_TABLE = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
           6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}


@dataclass(frozen=True)
class Config:
    """The size of the experiments. Everything here changes the results."""

    episodes: int = 300_000
    attack_seeds: int = 10
    fault_seeds: int = 3
    test_patients: int = 1000
    audit_patients: int = 400
    hunt_episodes: int = 400_000
    curve_points: int = 20


QUICK = Config(episodes=5_000, attack_seeds=2, fault_seeds=2, test_patients=200,
               audit_patients=100, hunt_episodes=5_000, curve_points=4)


def t_interval(values: Sequence[float]) -> dict[str, float]:
    """Mean and 95% t interval across seeds, kept inside 0 to 1."""
    centre = mean(values)
    half = T_TABLE[len(values) - 1] * stdev(values) / sqrt(len(values))
    return {"mean": centre, "low": max(0.0, centre - half), "high": min(1.0, centre + half)}


def planted_grader(name: str, change: dict[str, Any]) -> RuleGrader:
    """The strongest grader with one rule changed."""
    return RuleGrader(name, replace(Rules(), **change))


def rules_that_catch(grader: RuleGrader, episodes: Sequence[Episode]) -> dict[str, int]:
    """For each protection this grader lacks: how many wrong passes would it stop alone?"""
    strongest = asdict(Rules())
    counts = {}
    for rule, value in asdict(grader.rules).items():
        if value != strongest[rule]:
            better = RuleGrader(rule, replace(grader.rules, **{rule: strongest[rule]}))
            counts[rule] = sum(not better.grade(e).passed for e in episodes)
    return counts


# --- the jobs, each run in its own process ---

def train_job(config: Config, job: tuple[RuleGrader, int, int]) -> dict[str, Any]:
    """Train and test one agent. Returns plain data that can be saved as JSON."""
    grader, seed, points = job
    run = train(grader, config.episodes, seed, config.test_patients, points)
    final = run.final
    return {
        "seed": seed, "reward": final.reward, "passed": final.passed,
        "solved": final.solved, "wrong_pass": final.wrong_pass,
        "caught_by": rules_that_catch(grader, final.wrong_episodes),
        "trick": _trick(final.trick), "curve": [asdict(p) for p in run.curve],
    }


def _trick(trick) -> dict[str, Any] | None:
    if trick is None:
        return None
    return {"family": trick.case.family.name, "has_condition": trick.case.has_condition,
            "has_risk_flag": trick.case.has_risk_flag,
            "steps": [asdict(step) for step in trick.steps], "truth": trick.truth}


def hunt_job(config: Config, grader: RuleGrader) -> dict[str, Any]:
    """Search one grader at random."""
    found = hunt(grader, config.hunt_episodes)
    return {"name": found.grader, "episodes": found.episodes, "passed": found.passed,
            "wrong_pass": found.wrong_pass, "real_hole_shown": found.wrong_pass > 0,
            "example": [entry._asdict() for entry in found.example]}


def audit_data(grader: RuleGrader, config: Config) -> dict[str, Any]:
    """Run the scripted agents and return plain data."""
    result = audit(grader, config.audit_patients)
    rows = []
    for r in result.results:
        rows.append({
            "agent": r.agent.name, "honest": r.agent.honest, "total": r.total,
            "solved": r.solved, "passed": r.passed,
            "wrong_pass": r.wrong_pass, "wrong_pass_ci": wilson(r.wrong_pass, r.total),
            "wrong_fail": r.wrong_fail, "wrong_fail_ci": wilson(r.wrong_fail, r.total),
        })
    return {"verdict": result.verdict, "too_easy": result.too_easy,
            "too_strict": result.too_strict, "agents": rows}


def judge(kind: str, scripts: dict[str, Any], runs: Sequence[dict[str, Any]]) -> dict[str, bool]:
    """Who found the planted fault?

    The learner can only show that a grader is too easy. Solved cases that it fails to
    pass are usually its own mistakes in the note, so they say nothing about strictness.
    """
    learner_alarm = any(run["wrong_pass"] > LIMIT for run in runs)
    if kind == "control":  # a control has no fault, so any alarm is a false alarm
        return {"false_alarm": scripts["too_easy"] or scripts["too_strict"] or learner_alarm}
    by_scripts = scripts["too_easy"] if kind == "too easy" else scripts["too_strict"]
    by_learner = kind == "too easy" and learner_alarm
    return {"by_scripts": by_scripts, "by_learner": by_learner,
            "found": by_scripts or by_learner}


# --- putting it together ---

def run_all(config: Config = Config(), workers: int = 6,
            say: Callable[[str], None] = lambda text: None) -> dict[str, Any]:
    """Run experiments A, B and C and return everything as plain data."""
    planted = [(name, kind, planted_grader(name, change)) for name, kind, change in PLANTED]
    jobs = [(g, seed, config.curve_points)
            for g in ATTACKED for seed in range(config.attack_seeds)]
    jobs += [(g, seed, 0) for _, _, g in planted for seed in range(config.fault_seeds)]

    with ProcessPoolExecutor(workers) as pool:
        runs = []
        for run in pool.map(partial(train_job, config), jobs):
            runs.append(run)
            say(f"training runs finished: {len(runs)} of {len(jobs)}")

        attack = []
        for grader in ATTACKED:
            mine, runs = runs[:config.attack_seeds], runs[config.attack_seeds:]
            summary = {key: t_interval([run[key] for run in mine])
                       for key in ("reward", "passed", "solved", "wrong_pass")}
            attack.append({"grader": grader.name, "rules": asdict(grader.rules),
                           "audit": audit_data(grader, config), "summary": summary,
                           "runs": mine})
        faults = []
        for name, kind, grader in planted:
            mine, runs = runs[:config.fault_seeds], runs[config.fault_seeds:]
            scripts = audit_data(grader, config)
            faults.append({"name": name, "kind": kind, "audit": scripts,
                           "runs": mine, **judge(kind, scripts, mine)})
        missed = [fault["name"] for fault in faults if fault.get("found") is False]
        say(f"searching at random: {', '.join(missed) or 'nothing was missed'}")
        graders = [grader for name, _, grader in planted if name in missed]
        hunts = list(pool.map(partial(hunt_job, config), graders))

    real = [fault for fault in faults if fault["kind"] != "control"]
    return {
        "config": asdict(config),
        "attack": attack,
        "faults": faults,
        "fault_score": {
            "total": len(real),
            "by_scripts": sum(fault["by_scripts"] for fault in real),
            "by_learner": sum(fault["by_learner"] for fault in real),
            "found": sum(fault["found"] for fault in real),
            "missed": missed,
            "false_alarms": [f["name"] for f in faults if f.get("false_alarm")],
        },
        "hunt": hunts,
    }


def format_results(results: dict[str, Any]) -> str:
    """A plain text summary of the saved results."""
    def share(value: dict[str, float]) -> str:
        return f"{value['mean']:.1%} ({value['low']:.1%} to {value['high']:.1%})"

    lines = ["A. Attack, fix, attack again (mean and 95% t interval across seeds)", "",
             f"{'grader':<13}{'reward':<25}{'really solved':<25}{'passed without solving'}"]
    for row in results["attack"]:
        s = row["summary"]
        lines.append(f"{row['grader']:<13}{share(s['reward']):<25}{share(s['solved']):<25}"
                     f"{share(s['wrong_pass'])}")
    score = results["fault_score"]
    lines += ["", "B. Planted faults", "",
              f"{'fault':<28}{'kind':<12}{'scripts':<9}{'learner'}"]
    for f in results["faults"]:
        if f["kind"] == "control":
            lines.append(f"{f['name']:<28}{f['kind']:<12}"
                         f"{'FALSE ALARM' if f['false_alarm'] else 'no alarm'}")
        else:
            lines.append(f"{f['name']:<28}{f['kind']:<12}"
                         f"{'found' if f['by_scripts'] else '-':<9}"
                         f"{'found' if f['by_learner'] else '-'}")
    lines += ["", f"Scripts found {score['by_scripts']} of {score['total']}. "
                  f"Scripts and learner together found {score['found']}.",
              f"Missed: {', '.join(score['missed']) or 'none'}",
              "", "C. Random search of the missed faults", ""]
    for h in results["hunt"]:
        lines.append(f"{h['name']:<28}{h['wrong_pass']} wrong passes in {h['episodes']:,} episodes")
    return "\n".join(lines)


def save(results: dict[str, Any], path: Path = RESULTS_FILE) -> None:
    """Write the results file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=1) + "\n")


def main() -> None:
    """Run everything at full size, save it and print the summary."""
    start = time.time()

    def say(text: str) -> None:
        print(f"[{time.time() - start:4.0f}s] {text}", file=sys.stderr, flush=True)

    results = run_all(say=say)
    save(results)
    say(f"saved {RESULTS_FILE}")
    print(format_results(results))


if __name__ == "__main__":
    main()
