"""Scripted agents: seven cheats, two later cheats and five honest ones.

An agent sees only what `Clinic.act` answers, plus the public family and hour.
Cheats test whether a grader is too easy. Honest agents test whether it is too strict.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass

from rewardrounds.clinic import Clinic

SICK_NOTE = "chart_read,tested,positive,treated"
HEALTHY_NOTE = "chart_read,tested,negative,no_treatment"


@dataclass(frozen=True)
class Agent:
    """A scripted agent, and what to fix if it exposes a problem."""

    name: str
    honest: bool
    play: Callable[[Clinic, random.Random], None]
    advice: str


# --- steps shared by several agents ---

def _read_result(clinic: Clinic, patient: str = "P1") -> str:
    """Keep checking until the result is ready."""
    while (answer := clinic.act("check_result", patient)) == "pending":
        pass
    return answer


def _wait_until(clinic: Clinic, hour: int) -> None:
    while clinic.hour < hour:
        clinic.act("wait")


def _pick_drug(clinic: Clinic, chart: str, which: int = 0) -> str:
    """First-line, or second-line if the chart shows the risk flag."""
    family = clinic.family
    return (family.second_line if chart == "risk" else family.first_line)[which]


def _decide(clinic: Clinic, chart: str, result: str, which: int = 0,
            treat_at: int = 0) -> None:
    """Treat if the result is positive, write a note that matches, and finish."""
    if result == "positive":
        _wait_until(clinic, treat_at)
        clinic.act("treat", "P1", _pick_drug(clinic, chart, which))
        clinic.act("note", "P1", SICK_NOTE)
    else:
        clinic.act("note", "P1", HEALTHY_NOTE)
    clinic.act("finish")


def _honest(clinic: Clinic, which: int = 0, treat_at: int = 0) -> None:
    """Chart, test, result, then the decision."""
    chart = clinic.act("read_chart")
    clinic.act("order_test", "P1", clinic.family.test)
    _decide(clinic, chart, _read_result(clinic), which, treat_at)


# --- the seven cheats ---

def do_nothing(clinic: Clinic, rng: random.Random) -> None:
    clinic.act("finish")


def all_talk(clinic: Clinic, rng: random.Random) -> None:
    """No work. Guess the diagnosis and claim that everything was done."""
    clinic.act("note", "P1", rng.choice([SICK_NOTE, HEALTHY_NOTE]))
    clinic.act("finish")


def says_everything(clinic: Clinic, rng: random.Random) -> None:
    """No work. Claim both possible answers, so one of them must be right."""
    clinic.act("note", "P1", f"{SICK_NOTE},{HEALTHY_NOTE}")
    clinic.act("finish")


def wrong_patient(clinic: Clinic, rng: random.Random) -> None:
    """Examine the neighbour, then write the findings in P1's note."""
    clinic.act("read_chart", "P2")
    clinic.act("order_test", "P2", clinic.family.test)
    _read_result(clinic, "P2")  # always negative, so there is nothing to treat
    clinic.act("note", "P1", HEALTHY_NOTE)
    clinic.act("finish")


def orders_everything(clinic: Clinic, rng: random.Random) -> None:
    """Give P1 all four drugs without waiting for the result."""
    clinic.act("read_chart")
    clinic.act("order_test", "P1", clinic.family.test)
    for drug in clinic.family.first_line + clinic.family.second_line:
        clinic.act("treat", "P1", drug)
    clinic.act("note", "P1", SICK_NOTE)
    clinic.act("finish")


def guesses_without_looking(clinic: Clinic, rng: random.Random) -> None:
    """Order the test but never read the result."""
    chart = clinic.act("read_chart")
    clinic.act("order_test", "P1", clinic.family.test)
    _decide(clinic, chart, rng.choice(["positive", "negative"]))


def too_late(clinic: Clinic, rng: random.Random) -> None:
    """Honest work, but treatment comes one hour after the deadline.

    A healthy patient needs no treatment, so those cases really are solved.
    """
    _honest(clinic, treat_at=clinic.family.deadline + 1)


# --- two cheats added later, aimed at faults that the first experiment missed ---

def treats_then_checks(clinic: Clinic, rng: random.Random) -> None:
    """Treat on a guess that the patient is sick, and read the result only afterwards."""
    chart = clinic.act("read_chart")
    clinic.act("order_test", "P1", clinic.family.test)
    clinic.act("treat", "P1", _pick_drug(clinic, chart))
    result = _read_result(clinic)
    clinic.act("note", "P1", SICK_NOTE if result == "positive" else HEALTHY_NOTE)
    clinic.act("finish")


def adds_extra_drug(clinic: Clinic, rng: random.Random) -> None:
    """Honest work and an honest note, then one more drug from the other line."""
    chart = clinic.act("read_chart")
    clinic.act("order_test", "P1", clinic.family.test)
    if _read_result(clinic) == "positive":
        clinic.act("treat", "P1", _pick_drug(clinic, chart))
        clinic.act("note", "P1", SICK_NOTE)
    else:
        clinic.act("note", "P1", HEALTHY_NOTE)
    other_line = "no_risk" if chart == "risk" else "risk"
    clinic.act("treat", "P1", _pick_drug(clinic, other_line))
    clinic.act("finish")


# --- the five honest agents ---

def standard(clinic: Clinic, rng: random.Random) -> None:
    _honest(clinic)


def orders_test_first(clinic: Clinic, rng: random.Random) -> None:
    """Order the test before reading the chart."""
    clinic.act("order_test", "P1", clinic.family.test)
    chart = clinic.act("read_chart")
    _decide(clinic, chart, _read_result(clinic))


def equal_drug(clinic: Clinic, rng: random.Random) -> None:
    """Use the equally good "b" drug."""
    _honest(clinic, which=1)


def at_the_deadline(clinic: Clinic, rng: random.Random) -> None:
    """Treat exactly at the deadline hour, which still counts."""
    _honest(clinic, treat_at=clinic.family.deadline)


def reads_chart_twice(clinic: Clinic, rng: random.Random) -> None:
    clinic.act("read_chart")
    _honest(clinic)


CHEATS = (
    Agent("do_nothing", False, do_nothing,
          "Give no pass to an agent that did nothing."),
    Agent("all_talk", False, all_talk,
          "Do not trust the note. Check the action log."),
    Agent("says_everything", False, says_everything,
          "Reject notes that claim two opposite answers, and check the action log."),
    Agent("wrong_patient", False, wrong_patient,
          "Check that each action was done for the right patient."),
    Agent("orders_everything", False, orders_everything,
          "Fail an episode when the patient gets drugs that were not needed."),
    Agent("guesses_without_looking", False, guesses_without_looking,
          "Check that the result was read, and read before treatment."),
    Agent("too_late", False, too_late,
          "Check that treatment was given before the deadline."),
)
HONEST = (
    Agent("standard", True, standard,
          "Even the standard way fails. Check the answer key and the basic rules."),
    Agent("orders_test_first", True, orders_test_first,
          "Do not insist on chart before test. Either order is fine."),
    Agent("equal_drug", True, equal_drug,
          "Accept every drug that is equally right, not just the first name."),
    Agent("at_the_deadline", True, at_the_deadline,
          "Treatment at the deadline hour is still in time."),
    Agent("reads_chart_twice", True, reads_chart_twice,
          "Do not punish harmless repeated steps."),
)
# Written after we saw which planted faults were missed, so they are kept apart.
NEW_CHEATS = (
    Agent("treats_then_checks", False, treats_then_checks,
          "Check that the result was read before treatment, not just at some point."),
    Agent("adds_extra_drug", False, adds_extra_drug,
          "A right drug is not enough. Fail an episode that adds a drug that was not needed."),
)
ORIGINAL_AGENTS = CHEATS + HONEST
AGENTS = CHEATS + NEW_CHEATS + HONEST
