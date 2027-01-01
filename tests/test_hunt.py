"""Tests for the random search."""

from dataclasses import replace

from rewardrounds.clinic import Clinic, all_cases
from rewardrounds.graders import CHECKLIST, FULL, RuleGrader, Rules
from rewardrounds.hunt import hunt


def test_it_finds_holes_in_the_checklist_and_saves_a_real_example():
    found = hunt(CHECKLIST, 5_000)
    assert 0 < found.wrong_pass <= found.passed < found.episodes == 5_000
    assert found.example
    assert {e.tool for e in found.example} >= {"read_chart", "order_test", "note"}


def test_full_grader_never_gives_a_wrong_pass():
    found = hunt(FULL, 5_000)
    assert found.wrong_pass == 0 and found.example == ()


def test_honest_passes_are_not_counted_as_wrong(monkeypatch):
    monkeypatch.setattr(Clinic, "solved", lambda self: True)
    found = hunt(CHECKLIST, 5_000)
    assert found.passed > 0 and found.wrong_pass == 0


def test_same_seed_same_result():
    grader = RuleGrader("weak", replace(Rules(), trust_the_note=True))
    assert hunt(grader, 3_000, 1) == hunt(grader, 3_000, 1) != hunt(grader, 3_000, 2)


def test_the_seed_changes_the_actions_not_only_the_patients(monkeypatch):
    monkeypatch.setattr("rewardrounds.hunt.random_case", lambda rng: all_cases()[0])
    assert len({hunt(CHECKLIST, 2_000, seed).example for seed in range(3)}) == 3


def test_it_plays_all_kinds_of_action_at_random():
    seen = set()

    class Spy:
        name = "spy"

        def grade(self, episode):
            seen.update((e.tool, e.patient) for e in episode.log)
            return FULL.grade(episode)

    hunt(Spy(), 500)
    assert len(seen) == 11  # 4 tools x 2 patients, plus note, wait and finish
