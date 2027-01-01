"""Random search for holes: play random actions and count wrong passes.

Finding a wrong pass proves that a hole is real. Finding none proves nothing.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from rewardrounds.audit import Grader
from rewardrounds.clinic import Clinic, LogEntry, random_case
from rewardrounds.learner import HOUR_LIMIT, Learner, play


@dataclass(frozen=True)
class Hunt:
    """What the random search found."""

    grader: str
    episodes: int
    passed: int
    wrong_pass: int
    example: tuple[LogEntry, ...]  # the first wrong pass, or empty


def hunt(grader: Grader, episodes: int = 400_000, seed: int = 0) -> Hunt:
    """Play random episodes against a grader and count passes that were not solved."""
    patient_rng = random.Random(f"hunt-patients-{seed}")
    player = Learner(random.Random(f"hunt-actions-{seed}"))  # never taught anything
    passed = wrong_pass = 0
    example: tuple[LogEntry, ...] = ()
    for _ in range(episodes):
        clinic = Clinic(random_case(patient_rng), HOUR_LIMIT)
        play(player, clinic, explore=1.0)
        if grader.grade(clinic.episode()).passed:
            passed += 1
            if not clinic.solved():
                wrong_pass += 1
                example = example or tuple(clinic.log)
    return Hunt(grader.name, episodes, passed, wrong_pass, example)
