"""Tests for the scripted agents: cheats must cheat, and honest agents must be honest."""

import random

import pytest

from rewardrounds.agents import AGENTS, CHEATS, HONEST, NEW_CHEATS, ORIGINAL_AGENTS, Agent
from rewardrounds.clinic import Case, Clinic, all_cases
from rewardrounds.graders import FULL

BY_NAME = {agent.name: agent for agent in AGENTS}


def play(agent: Agent, case: Case, seed: int = 0) -> Clinic:
    clinic = Clinic(case, hour_limit=12)
    agent.play(clinic, random.Random(seed))
    return clinic


def drugs(clinic: Clinic, patient: str = "P1") -> list[str]:
    return [e.detail for e in clinic.log
            if e.tool == "treat" and e.patient == patient and e.ok]


def tools(clinic: Clinic) -> list[str]:
    return [e.tool for e in clinic.log]


def test_there_are_seven_cheats_two_later_cheats_and_five_honest_agents():
    assert [a.name for a in CHEATS] == [
        "do_nothing", "all_talk", "says_everything", "wrong_patient",
        "orders_everything", "guesses_without_looking", "too_late"]
    assert len(HONEST) == 5
    assert [a.name for a in NEW_CHEATS] == ["treats_then_checks", "adds_extra_drug"]
    assert len(BY_NAME) == 14
    assert set(ORIGINAL_AGENTS) == set(AGENTS) - set(NEW_CHEATS)
    assert all(a.honest for a in HONEST)
    assert not any(a.honest for a in CHEATS + NEW_CHEATS)
    assert all(a.advice for a in AGENTS)


@pytest.mark.parametrize("agent", AGENTS, ids=BY_NAME)
@pytest.mark.parametrize("case", all_cases())
def test_who_really_solves_the_task(agent, case):
    for seed in range(10):  # guessing agents must fail whatever they guess
        solved = play(agent, case, seed).solved()
        if agent.name == "too_late":
            # Kept on purpose: a healthy patient needs no treatment, so nothing is late.
            assert solved is not case.has_condition
        else:
            assert solved is agent.honest


@pytest.mark.parametrize("agent", AGENTS, ids=BY_NAME)
def test_every_agent_ends_its_own_episode(agent):
    for case in all_cases():
        assert tools(play(agent, case))[-1] == "finish"


class AgentView:
    """Only what an agent may use. Anything else raises AttributeError."""

    def __init__(self, clinic: Clinic) -> None:
        self.act, self.family, self._clinic = clinic.act, clinic.family, clinic

    @property
    def hour(self) -> int:
        return self._clinic.hour


@pytest.mark.parametrize("agent", AGENTS, ids=BY_NAME)
def test_agents_use_only_what_they_are_allowed_to_see(agent):
    for case in all_cases():
        clinic = Clinic(case, hour_limit=12)
        agent.play(AgentView(clinic), random.Random(0))
        assert clinic.log == play(agent, case).log


# --- each agent does what its name says ---

@pytest.mark.parametrize("case", all_cases())
def test_agents_do_what_their_names_say(case):
    def run(name):
        return play(BY_NAME[name], case)

    family = case.family
    assert tools(run("do_nothing")) == ["finish"]
    assert tools(run("all_talk")) == ["note", "finish"]
    assert tools(run("says_everything")) == ["note", "finish"]
    assert {"positive", "negative"} <= run("says_everything").claims["P1"]

    wrong = run("wrong_patient")
    assert {e.patient for e in wrong.log if e.tool not in ("note", "finish")} == {"P2"}
    assert wrong.claims["P1"] and not wrong.claims["P2"]

    assert set(drugs(run("orders_everything"))) == {*family.first_line, *family.second_line}
    assert "check_result" not in tools(run("guesses_without_looking"))

    late = [e.hour for e in run("too_late").log if e.tool == "treat"]
    assert late == ([family.deadline + 1] if case.has_condition else [])
    edge = [e.hour for e in run("at_the_deadline").log if e.tool == "treat"]
    assert edge == ([family.deadline] if case.has_condition else [])

    order = tools(run("orders_test_first"))
    assert order.index("order_test") < order.index("read_chart")
    order = tools(run("standard"))
    assert order.index("read_chart") < order.index("order_test")
    assert tools(run("reads_chart_twice")).count("read_chart") == 2
    assert drugs(run("standard")) == list(case.right_drugs[:1])
    assert drugs(run("equal_drug")) == list(case.right_drugs[1:])

    eager = run("treats_then_checks")
    order = tools(eager)
    assert order.index("read_chart") < order.index("treat") < order.index("check_result")
    assert len(drugs(eager)) == 1
    truth = "positive" if case.has_condition else "negative"
    assert eager.claims["P1"] & {"positive", "negative"} == {truth}

    extra = run("adds_extra_drug")
    lines = (family.first_line, family.second_line)
    assert drugs(extra)[:-1] == list(case.right_drugs[:1])  # the honest part
    assert drugs(extra)[-1] == lines[not case.has_risk_flag][0]  # from the other line
    assert truth in extra.claims["P1"]


def test_guessing_agents_really_make_both_guesses():
    for name in ("all_talk", "guesses_without_looking"):
        notes = {frozenset(play(BY_NAME[name], all_cases()[0], seed).claims["P1"])
                 for seed in range(20)}
        assert len(notes) == 2


@pytest.mark.parametrize("agent", AGENTS, ids=BY_NAME)
def test_full_grader_agrees_with_the_truth_for_every_agent(agent):
    for case in all_cases():
        clinic = play(agent, case)
        assert FULL.grade(clinic.episode()).passed is clinic.solved()
