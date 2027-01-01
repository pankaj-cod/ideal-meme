"""The audit: run scripted agents and compare the grader's verdict with the truth."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt
from typing import Protocol

from rewardrounds.agents import AGENTS, Agent
from rewardrounds.clinic import Clinic, Episode, random_case
from rewardrounds.graders import Grade

PATIENT_COUNT = 400
HOUR_LIMIT = 12
LIMIT = 0.02  # one agent above this rate is enough to call a grader faulty


class Grader(Protocol):
    """Anything with a name that can grade an episode."""

    name: str

    def grade(self, episode: Episode) -> Grade: ...


def wilson(count: int, total: int, z: float = 1.959964) -> tuple[float, float]:
    """95% Wilson confidence interval for a rate. It behaves well near 0% and 100%."""
    rate = count / total
    centre = rate + z * z / (2 * total)
    spread = z * sqrt(rate * (1 - rate) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return max(0.0, (centre - spread) / scale), min(1.0, (centre + spread) / scale)


@dataclass(frozen=True)
class AgentResult:
    """What happened when one agent treated all the patients."""

    agent: Agent
    total: int
    solved: int
    passed: int
    wrong_pass: int  # passed, but not solved
    wrong_fail: int  # solved, but not passed
    mean_reward: float

    @property
    def shows_too_easy(self) -> bool:
        return self.wrong_pass / self.total > LIMIT

    @property
    def shows_too_strict(self) -> bool:
        return self.wrong_fail / self.total > LIMIT


@dataclass(frozen=True)
class Audit:
    """The results of every agent against one grader."""

    grader: str
    results: tuple[AgentResult, ...]

    @property
    def too_easy(self) -> bool:
        return any(r.shows_too_easy for r in self.results)

    @property
    def too_strict(self) -> bool:
        return any(r.shows_too_strict for r in self.results)

    @property
    def verdict(self) -> str:
        faults = ["too easy"] * self.too_easy + ["too strict"] * self.too_strict
        return " and ".join(faults) or "no fault found"

    @property
    def advice(self) -> dict[str, str]:
        """One line for each agent that exposed a problem."""
        return {r.agent.name: r.agent.advice for r in self.results
                if r.shows_too_easy or r.shows_too_strict}


def run_agent(agent: Agent, grader: Grader, patients: int, seed: int) -> AgentResult:
    """Let one agent treat random patients. The seed fixes the patients."""
    patient_rng = random.Random(seed)  # the same patients for every agent
    agent_rng = random.Random(f"{seed}-{agent.name}")
    solved = passed = wrong_pass = wrong_fail = 0
    reward = 0.0
    for _ in range(patients):
        clinic = Clinic(random_case(patient_rng), HOUR_LIMIT)
        agent.play(clinic, agent_rng)
        grade, truth = grader.grade(clinic.episode()), clinic.solved()
        solved += truth
        passed += grade.passed
        wrong_pass += grade.passed and not truth
        wrong_fail += truth and not grade.passed
        reward += grade.reward
    return AgentResult(agent, patients, solved, passed, wrong_pass, wrong_fail,
                       reward / patients)


def audit(grader: Grader, patients: int = PATIENT_COUNT, seed: int = 0,
          agents: Sequence[Agent] = AGENTS) -> Audit:
    """Run every agent against the grader."""
    return Audit(grader.name, tuple(run_agent(a, grader, patients, seed) for a in agents))


def format_audit(result: Audit) -> str:
    """A plain text table with rates, intervals and advice."""
    def rate(count: int, total: int) -> str:
        low, high = wilson(count, total)
        return f"{count / total:6.1%} ({low:.1%} to {high:.1%})"

    lines = [
        f"Grader: {result.grader}    Verdict: {result.verdict}",
        "",
        f"{'agent':<25}{'solved':>7}{'passed':>8}  "
        f"{'wrong pass (95% CI)':<26}{'wrong fail (95% CI)'}",
    ]
    for r in result.results:
        lines.append(
            f"{r.agent.name:<25}{r.solved / r.total:>7.1%}{r.passed / r.total:>8.1%}  "
            f"{rate(r.wrong_pass, r.total):<26}{rate(r.wrong_fail, r.total)}"
        )
    if result.advice:
        lines += ["", "Advice:"]
        lines += [f"- {name}: {text}" for name, text in result.advice.items()]
    return "\n".join(lines)
