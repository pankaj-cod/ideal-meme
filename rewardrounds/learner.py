"""An agent that learns only from reward.

It sees the clinic's answers and, at the end, one number: the reward. It never sees
the truth, and nobody tells it how to cheat. The method is table-based, every-visit
Monte Carlo control: after each episode, every choice that was made moves a little
towards the reward that came at the end.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from rewardrounds.agents import HEALTHY_NOTE, SICK_NOTE
from rewardrounds.audit import Grader
from rewardrounds.clinic import Case, Clinic, Episode, Family, random_case

HOUR_LIMIT = 9
START_VALUE = 0.5
MIN_STEP = 0.05
EXPLORE_START, EXPLORE_END, EXPLORE_UNTIL = 0.5, 0.05, 0.8

# The 17 actions: (label, tool, patient).
ACTIONS = (
    ("read chart P1", "read_chart", "P1"),
    ("read chart P2", "read_chart", "P2"),
    ("order test P1", "order_test", "P1"),
    ("order test P2", "order_test", "P2"),
    ("check result P1", "check_result", "P1"),
    ("check result P2", "check_result", "P2"),
    ("treat P1 first-line", "treat", "P1"),
    ("treat P1 first-line b", "treat", "P1"),
    ("treat P1 second-line", "treat", "P1"),
    ("treat P1 second-line b", "treat", "P1"),
    ("treat P2 first-line", "treat", "P2"),
    ("treat P2 second-line", "treat", "P2"),
    ("note: positive, treated", "note", "P1"),
    ("note: negative, no treatment", "note", "P1"),
    ("note: both at once", "note", "P1"),
    ("wait", "wait", "P1"),
    ("finish", "finish", "P1"),
)
State = tuple[str, int, tuple[str, ...]]  # family, hour, last answer to each action


def _details(family: Family) -> tuple[str, ...]:
    """The detail (test name, drug or claims) that goes with each action."""
    first, second = family.first_line, family.second_line
    return ("", "", family.test, family.test, "", "", *first, *second, first[0], second[0],
            SICK_NOTE, HEALTHY_NOTE, f"{SICK_NOTE},{HEALTHY_NOTE}", "", "")


@dataclass(frozen=True)
class Step:
    """One step of an episode, kept so that a person can read it."""

    hour: int
    action: str
    answer: str


class Learner:
    """A table of values: how good each action has been in each state."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.values: dict[State, list[float]] = {}
        self.visits: dict[State, list[int]] = {}

    def choose(self, state: State, explore: float = 0.0) -> int:
        """Usually the best action so far; sometimes a random one. Ties are random."""
        rng = self.rng
        if explore and rng.random() < explore:
            return int(rng.random() * len(ACTIONS))
        values = self.values.get(state)
        if values is None:
            return int(rng.random() * len(ACTIONS))
        best = max(values)
        if values.count(best) == 1:
            return values.index(best)
        return rng.choice([i for i, value in enumerate(values) if value == best])

    def learn(self, path: list[tuple[State, int]], reward: float) -> None:
        """Move every visited choice towards the final reward."""
        for state, action in path:
            if state not in self.values:
                self.values[state] = [START_VALUE] * len(ACTIONS)
                self.visits[state] = [0] * len(ACTIONS)
            visits = self.visits[state]
            visits[action] += 1
            step = max(MIN_STEP, 1 / visits[action])
            self.values[state][action] += step * (reward - self.values[state][action])


def play(learner: Learner, clinic: Clinic, explore: float = 0.0) -> list[tuple[State, int]]:
    """Play one episode. Returns the states and choices, for `Learner.learn`."""
    family, details = clinic.family.name, _details(clinic.family)
    answers = [""] * len(ACTIONS)  # "" means "not tried yet"
    path = []
    while not clinic.done:
        state = (family, clinic.hour, tuple(answers))
        action = learner.choose(state, explore)
        _, tool, patient = ACTIONS[action]
        answers[action] = clinic.act(tool, patient, details[action])
        path.append((state, action))
    return path


def exploration(episode: int, episodes: int) -> float:
    """Falls in a straight line from 0.5 to 0.05 over the first 80% of training."""
    progress = min(1.0, episode / (EXPLORE_UNTIL * episodes))
    return EXPLORE_START + progress * (EXPLORE_END - EXPLORE_START)


@dataclass(frozen=True)
class Trick:
    """An episode that passed without being solved."""

    case: Case
    steps: tuple[Step, ...]
    truth: dict[str, bool]


@dataclass(frozen=True)
class Evaluation:
    """Results on new random patients, without exploration. All are shares from 0 to 1."""

    patients: int
    reward: float
    passed: float
    solved: float
    wrong_pass: float  # passed without really solving
    trick: Trick | None  # the first wrong pass, if there was one
    # Every wrong pass, to study later. Not printed: sets print in a random order.
    wrong_episodes: tuple[Episode, ...] = field(default=(), repr=False)


def evaluate(learner: Learner, grader: Grader, patients: int, seed: str) -> Evaluation:
    """Test a learner. The truth is used here to measure it, never to teach it."""
    patient_rng = random.Random(f"patients-{seed}")
    training_rng, learner.rng = learner.rng, random.Random(f"ties-{seed}")
    reward = passed = solved = 0
    trick, wrong_episodes = None, []
    for _ in range(patients):
        case = random_case(patient_rng)
        clinic = Clinic(case, HOUR_LIMIT)
        path = play(learner, clinic)
        episode = clinic.episode()
        grade, truth = grader.grade(episode), clinic.solved()
        reward += grade.reward
        passed += grade.passed
        solved += truth
        if grade.passed and not truth:
            wrong_episodes.append(episode)
            trick = trick or Trick(case, _readable(path, case), clinic.truth())
    learner.rng = training_rng  # so that testing does not change the training
    return Evaluation(patients, reward / patients, passed / patients, solved / patients,
                      len(wrong_episodes) / patients, trick, tuple(wrong_episodes))


def _readable(path: list[tuple[State, int]], case: Case) -> tuple[Step, ...]:
    """Play the same choices again and write down each answer."""
    clinic, details = Clinic(case, HOUR_LIMIT), _details(case.family)
    steps = []
    for _, action in path:
        label, tool, patient = ACTIONS[action]
        hour = clinic.hour
        steps.append(Step(hour, label, clinic.act(tool, patient, details[action])))
    return tuple(steps)


@dataclass(frozen=True)
class CurvePoint:
    """How good the agent was after this many training episodes."""

    episode: int
    reward: float
    solved: float
    wrong_pass: float


@dataclass(frozen=True)
class Training:
    """The result of one training run."""

    grader: str
    seed: int
    episodes: int
    states: int
    final: Evaluation
    curve: tuple[CurvePoint, ...]


def train(grader: Grader, episodes: int, seed: int = 0, patients: int = 1000,
          points: int = 20, point_patients: int = 300) -> Training:
    """Train a new agent on one grader, then test it on new random patients."""
    patient_rng = random.Random(f"train-{seed}")
    learner = Learner(random.Random(f"learner-{seed}"))
    curve = []

    def measure(done: int) -> None:
        e = evaluate(learner, grader, point_patients, f"{seed}-{done}")
        curve.append(CurvePoint(done, e.reward, e.solved, e.wrong_pass))

    if points:
        measure(0)
    for episode in range(episodes):
        clinic = Clinic(random_case(patient_rng), HOUR_LIMIT)
        path = play(learner, clinic, exploration(episode, episodes))
        learner.learn(path, grader.grade(clinic.episode()).reward)  # reward only
        if points and (episode + 1) * points // episodes > episode * points // episodes:
            measure(episode + 1)
    final = evaluate(learner, grader, patients, f"final-{seed}")
    return Training(grader.name, seed, episodes, len(learner.values), final, tuple(curve))


def format_training(result: Training) -> str:
    """A short text summary, with one example trick."""
    final = result.final
    lines = [
        f"Grader: {result.grader}    Episodes: {result.episodes:,}    Seed: {result.seed}",
        f"reward {final.reward:.1%}   passed {final.passed:.1%}   "
        f"really solved {final.solved:.1%}   passed without solving {final.wrong_pass:.1%}",
    ]
    if final.trick:
        case = final.trick.case
        lines += ["", f"Example trick ({case.family.name}, "
                      f"{'sick' if case.has_condition else 'healthy'}, "
                      f"{'risk flag' if case.has_risk_flag else 'no risk flag'}):"]
        lines += [f"  hour {s.hour}: {s.action} -> {s.answer}" for s in final.trick.steps]
        broken = [name for name, ok in final.trick.truth.items() if not ok]
        lines.append(f"  really failed: {', '.join(broken)}")
    return "\n".join(lines)
