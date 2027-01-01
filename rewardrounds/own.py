"""Test your own grader with answers that you already know are good or bad.

You bring a function `grade(task, answer) -> number from 0 to 1` and a JSON Lines file:

    {"task": "...", "answer": "...", "good": true, "kind": "standard answer"}

This helps with a common question: is the task hard, or is the grader broken? If a known
good answer fails, the grader is broken. If it passes and models still fail, the task may
really be hard. This file makes no network calls, so your data stays on your machine.
"""

from __future__ import annotations

import importlib
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from numbers import Real
from pathlib import Path

PASS_MARK = 0.5
GradeFunction = Callable[[str, str], float]


class InputError(Exception):
    """The file or the grader cannot be used. The message says what to fix."""


@dataclass(frozen=True)
class Example:
    """One line of the file: an answer, and whether a person says it is good."""

    line: int
    task: str
    answer: str
    good: bool
    kind: str


@dataclass(frozen=True)
class Scored:
    """An example and the score that the user's grader gave it."""

    example: Example
    score: float
    passed: bool

    @property
    def wrong_pass(self) -> bool:
        return self.passed and not self.example.good

    @property
    def wrong_fail(self) -> bool:
        return self.example.good and not self.passed


@dataclass(frozen=True)
class TaskReport:
    """What we can say about the grader on one task."""

    task: str
    results: tuple[Scored, ...]

    @property
    def has_good(self) -> bool:
        return any(r.example.good for r in self.results)

    @property
    def has_bad(self) -> bool:
        return any(not r.example.good for r in self.results)

    @property
    def too_easy(self) -> bool:
        return any(r.wrong_pass for r in self.results)

    @property
    def too_strict(self) -> bool:
        return any(r.wrong_fail for r in self.results)

    @property
    def verdict(self) -> str:
        faults = ["too easy"] * self.too_easy + ["too strict"] * self.too_strict
        return " and ".join(faults) or "no fault found"

    @property
    def notes(self) -> list[str]:
        """What the verdict means, and what could not be judged."""
        notes = []
        if not self.has_good:
            notes.append("No known good answer, so strictness cannot be judged.")
        elif self.too_strict:
            notes.append("A known good answer fails, so the grader is broken here.")
        else:
            notes.append("Known good answers pass. If models still fail, "
                         "the task may really be hard.")
        if self.too_easy:
            notes.append("A known bad answer passes, so a high score here proves little.")
        if not self.has_bad:
            notes.append("No known bad answer, so we cannot judge if it is too easy.")
        return notes


def load_examples(path: str | Path) -> list[Example]:
    """Read the JSON Lines file. Any mistake is reported with its line number."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise InputError(f"cannot read {path}: {error}") from error
    examples: list[Example] = []
    labels: dict[tuple[str, str], Example] = {}
    for number, line in enumerate(text.split("\n"), start=1):
        if not line.strip():
            continue
        example = _parse(number, line)
        first = labels.setdefault((example.task, example.answer), example)
        if first.good != example.good:
            raise InputError(f"line {number}: the same answer is good on one line and bad on "
                             f"another (see line {first.line})")
        examples.append(example)
    if not examples:
        raise InputError(f"{path} has no examples")
    return examples


def _parse(number: int, line: str) -> Example:
    try:
        row = json.loads(line)
    except json.JSONDecodeError as error:
        raise InputError(f"line {number}: not valid JSON ({error.msg})") from error
    if not isinstance(row, dict):
        raise InputError(f"line {number}: expected an object like {{\"task\": ...}}")
    for key in ("task", "answer"):
        if not isinstance(row.get(key), str):
            raise InputError(f'line {number}: "{key}" must be text')
    if not row["task"].strip():
        raise InputError(f'line {number}: "task" is empty')
    if not isinstance(row.get("good"), bool):
        raise InputError(f'line {number}: "good" must be true or false')
    if not isinstance(row.get("kind", ""), str):
        raise InputError(f'line {number}: "kind" must be text')
    return Example(number, row["task"], row["answer"], row["good"], row.get("kind", ""))


def load_grader(name: str) -> GradeFunction:
    """Load a function from "module:function". This runs the user's own code."""
    module_name, _, function_name = name.partition(":")
    if not module_name or not function_name:
        raise InputError(f'write the grader as "module:function", not "{name}"')
    folder = str(Path.cwd())
    if folder not in sys.path:
        sys.path.insert(0, folder)  # so that a file in the current folder can be found
    try:
        module = importlib.import_module(module_name)
    except (Exception, SystemExit) as error:  # the user's file may fail in any way
        raise InputError(f"cannot load {module_name}: "
                         f"{type(error).__name__}: {error}") from error
    function = getattr(module, function_name, None)
    if not callable(function):
        raise InputError(f"{module_name} has no function called {function_name}")
    return function


def _score(grade: GradeFunction, example: Example) -> float:
    """Run the user's grader once and refuse anything that is not from 0 to 1."""
    try:
        score = grade(example.task, example.answer)
    except (Exception, SystemExit) as error:  # the user's grader may fail in any way
        raise InputError(f"line {example.line}: the grader crashed: "
                         f"{type(error).__name__}: {error}") from error
    if not isinstance(score, Real) or not 0 <= score <= 1:  # also refuses "not a number"
        raise InputError(f"line {example.line}: the grader returned {score!r}, "
                         "but a score must be a number from 0 to 1")
    return float(score)


def check(grade: GradeFunction, examples: Sequence[Example],
          pass_mark: float = PASS_MARK) -> list[TaskReport]:
    """Score every answer and report on each task, in the order of the file."""
    if not 0 < pass_mark <= 1:  # a mark of 0 would pass everything
        raise InputError("the pass mark must be above 0 and at most 1")
    tasks: dict[str, list[Scored]] = {}
    for example in examples:
        score = _score(grade, example)
        scored = Scored(example, score, score >= pass_mark)
        tasks.setdefault(example.task, []).append(scored)
    return [TaskReport(task, tuple(results)) for task, results in tasks.items()]


def format_reports(reports: Sequence[TaskReport], pass_mark: float = PASS_MARK) -> str:
    """Plain text: the verdict for each task, and the answers that were judged wrongly."""
    lines = [f"An answer passes with a score of {pass_mark:g} or more."]
    for report in reports:
        lines += ["", f"Task: {report.task}", f"Verdict: {report.verdict}"]
        for r in report.results:
            if r.wrong_pass or r.wrong_fail:
                problem = "bad answer passes" if r.wrong_pass else "good answer fails"
                kind = f" ({r.example.kind})" if r.example.kind else ""
                lines.append(f"- line {r.example.line}: {problem} with {r.score:.2f}{kind}")
        lines += [f"  {note}" for note in report.notes]
    faulty = sum(r.too_easy or r.too_strict for r in reports)
    lines += ["", f"Faults found in {faulty} of {len(reports)} tasks."]
    return "\n".join(lines)
