"""Tests for the audit: its counts, its intervals and its verdicts."""

from dataclasses import replace

import pytest

from rewardrounds.agents import AGENTS, CHEATS, HONEST, NEW_CHEATS, ORIGINAL_AGENTS
from rewardrounds.audit import LIMIT, AgentResult, Audit, audit, format_audit, wilson
from rewardrounds.graders import CHECKLIST, FULL, NOTE, Grade


class AlwaysPass:
    name = "always_pass"

    def grade(self, episode):
        return Grade(1.0, True, {})


class AlwaysFail:
    name = "always_fail"

    def grade(self, episode):
        return Grade(0.25, False, {})


def row(result: Audit, name: str) -> AgentResult:
    return next(r for r in result.results if r.agent.name == name)


# --- the intervals, checked against values worked out by hand from the formula ---

@pytest.mark.parametrize("count, total, low, high", [
    (0, 400, 0.0, 0.00951),      # z^2 / (n + z^2)
    (400, 400, 0.99049, 1.0),    # the mirror image
    (200, 400, 0.45123, 0.54877),
    (5, 10, 0.23659, 0.76341),
])
def test_wilson_interval(count, total, low, high):
    assert wilson(count, total) == pytest.approx((low, high), abs=1e-5)


# --- the counts ---

def test_a_grader_that_passes_everything_is_only_too_easy():
    result = audit(AlwaysPass())
    assert result.verdict == "too easy"
    for r in result.results:
        assert r.passed == r.total == 400
        assert r.wrong_pass == r.total - r.solved and r.wrong_fail == 0
        assert r.mean_reward == 1.0
    assert set(result.advice) == {a.name for a in CHEATS + NEW_CHEATS}


def test_a_grader_that_fails_everything_is_only_too_strict():
    result = audit(AlwaysFail())
    assert result.verdict == "too strict"
    for r in result.results:
        assert r.passed == r.wrong_pass == 0 and r.wrong_fail == r.solved
        assert r.mean_reward == 0.25
    # too_late is here because it really solves the healthy cases.
    assert set(result.advice) == {a.name for a in HONEST} | {"too_late"}


@pytest.mark.parametrize("count, over", [(8, False), (9, True)])
def test_a_rate_must_be_above_the_limit_not_equal_to_it(count, over):
    assert 8 / 400 == LIMIT
    easy = AgentResult(AGENTS[0], 400, 0, count, count, 0, 0.0)
    strict = AgentResult(AGENTS[0], 400, count, 0, 0, count, 0.0)
    assert (easy.shows_too_easy, easy.shows_too_strict) == (over, False)
    assert (strict.shows_too_easy, strict.shows_too_strict) == (False, over)


# --- the named graders ---

def test_checklist_is_too_easy_and_too_strict():
    result = audit(CHECKLIST, agents=ORIGINAL_AGENTS)
    assert result.too_easy and result.too_strict
    assert result.verdict == "too easy and too strict"
    assert set(result.advice) == {
        "wrong_patient", "orders_everything", "guesses_without_looking", "too_late",
        "equal_drug"}
    assert row(result, "equal_drug").shows_too_strict


def test_the_later_cheats_get_past_the_checklist_too():
    assert set(audit(CHECKLIST, agents=NEW_CHEATS).advice) == {
        "treats_then_checks", "adds_extra_drug"}


def test_full_is_neither():
    result = audit(FULL)
    assert result.verdict == "no fault found" and result.advice == {}


def test_note_grader_is_fooled_by_talk_alone():
    result = audit(NOTE)
    assert result.verdict == "too easy"
    assert row(result, "says_everything").wrong_pass == 400


def test_every_honest_agent_can_catch_a_strict_grader():
    """An honest agent is only useful if its own results can trigger the verdict."""
    for agent in HONEST:
        assert audit(AlwaysFail(), agents=[agent]).verdict == "too strict"


# --- repeatability ---

def test_same_seed_gives_the_same_audit_and_another_seed_does_not():
    assert audit(CHECKLIST, seed=3) == audit(CHECKLIST, seed=3)
    assert audit(CHECKLIST, seed=3) != audit(CHECKLIST, seed=4)


def test_the_seed_changes_the_patients_too():
    # too_late makes no guesses, so only different patients can change its result.
    too_late = [a for a in AGENTS if a.name == "too_late"]
    solved = {audit(FULL, seed=s, agents=too_late).results[0].solved for s in range(5)}
    assert len(solved) > 1


def test_every_agent_gets_the_same_patients():
    sick = {r.total - r.solved for r in audit(FULL, seed=5).results
            if r.agent.name == "too_late"}  # too_late fails exactly the sick patients
    strict = replace(FULL, rules=replace(FULL.rules, accept_equivalents=False))
    assert sick == {row(audit(strict, seed=5), "equal_drug").wrong_fail}


def test_the_table_shows_every_agent_the_verdict_and_the_advice():
    text = format_audit(audit(CHECKLIST))
    assert "too easy and too strict" in text
    assert all(agent.name in text for agent in AGENTS)
    assert "- equal_drug: Accept every drug" in text
    assert "Advice" not in format_audit(audit(FULL))
