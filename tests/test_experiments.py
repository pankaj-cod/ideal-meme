"""Tests for the experiments: the fixed graders, the statistics, the verdicts and the file."""

import json
from dataclasses import asdict, replace

import pytest

from rewardrounds import experiments
from rewardrounds.audit import audit
from rewardrounds.clinic import FAMILIES, Case, Clinic
from rewardrounds.experiments import (
    PLANTED, QUICK, Config, format_results, judge, planted_grader, rules_that_catch,
    run_all, save, t_interval, train_job)
from rewardrounds.graders import CHECKLIST, FIXED_ONCE, FIXED_TWICE, FULL, Rules
from rewardrounds.learner import train

TINY = replace(QUICK, episodes=300, test_patients=50, audit_patients=50,
               hunt_episodes=300, curve_points=2)


@pytest.fixture(scope="module")
def tiny():
    return run_all(TINY, workers=2)


def changed(new: Rules, old: Rules) -> set[str]:
    return {rule for rule, value in asdict(new).items() if value != asdict(old)[rule]}


# --- the fixed graders ---

def test_fixes_turn_on_exactly_the_rules_in_the_plan():
    assert changed(FIXED_ONCE.rules, CHECKLIST.rules) == {
        "check_patient", "block_extra_drugs", "check_result_seen", "evidence_first",
        "check_deadline", "accept_equivalents"}
    assert changed(FIXED_TWICE.rules, FIXED_ONCE.rules) == {
        "check_success", "block_contradictions", "block_neighbour_drugs"}
    assert changed(FULL.rules, FIXED_TWICE.rules) == {"check_no_treatment"}


def test_scripts_find_nothing_wrong_after_the_first_fix():
    """This is why a learning agent is needed: fixed_once still has holes."""
    assert audit(FIXED_ONCE).verdict == "no fault found"
    assert audit(FIXED_TWICE).verdict == "no fault found"


# --- the planted faults ---

def test_planted_list_matches_the_plan():
    kinds = [kind for _, kind, _ in PLANTED]
    assert [kinds.count(k) for k in ("too easy", "too strict", "control")] == [9, 3, 2]
    assert len({name for name, _, _ in PLANTED}) == 14
    for name, kind, change in PLANTED:
        grader = planted_grader(name, change)
        assert changed(grader.rules, FULL.rules) == set(change)
        assert len(change) == (0 if name == "no change" else 1)
        if change:
            rule, value = next(iter(change.items()))
            word = {True: "on", False: "off"}.get(value, str(value))
            assert name == f"{rule} {word}"


# --- statistics ---

def test_t_interval():
    # mean 0.5, standard deviation 0.1, so the half width is 4.303 * 0.1 / sqrt(3)
    assert t_interval([0.4, 0.5, 0.6]) == pytest.approx(
        {"mean": 0.5, "low": 0.25157, "high": 0.74843}, abs=1e-4)
    ten = [0.45, 0.55] * 5  # standard deviation 0.0527046, 9 degrees of freedom
    assert t_interval(ten) == pytest.approx(
        {"mean": 0.5, "low": 0.4623, "high": 0.5377}, abs=1e-4)
    assert t_interval([1.0, 0.9, 1.0])["high"] == 1.0  # a rate cannot be above 1
    assert t_interval([0.0, 0.1, 0.0])["low"] == 0.0


# --- who found a fault ---

def verdict(easy=False, strict=False):
    return {"too_easy": easy, "too_strict": strict}


@pytest.mark.parametrize("kind, scripts, wrong_passes, by_scripts, by_learner", [
    ("too easy", verdict(easy=True), [0, 0, 0], True, False),
    ("too easy", verdict(), [0, 0, 0.03], False, True),      # one seed is enough
    ("too easy", verdict(), [0.02, 0.02, 0.02], False, False),  # must be above 2%
    ("too easy", verdict(strict=True), [0, 0, 0], False, False),  # the wrong alarm
    ("too strict", verdict(strict=True), [0, 0, 0], True, False),
    ("too strict", verdict(easy=True), [0.5, 0.5, 0.5], False, False),
])
def test_judge_planted_faults(kind, scripts, wrong_passes, by_scripts, by_learner):
    runs = [{"wrong_pass": w} for w in wrong_passes]
    assert judge(kind, scripts, runs) == {
        "by_scripts": by_scripts, "by_learner": by_learner,
        "found": by_scripts or by_learner}


@pytest.mark.parametrize("scripts, wrong_pass, alarm", [
    (verdict(), 0, False), (verdict(easy=True), 0, True),
    (verdict(strict=True), 0, True), (verdict(), 0.5, True)])
def test_any_alarm_on_a_control_is_a_false_alarm(scripts, wrong_pass, alarm):
    assert judge("control", scripts, [{"wrong_pass": wrong_pass}]) == {"false_alarm": alarm}


def test_rules_that_catch_names_the_protection_a_trick_gets_around():
    clinic = Clinic(Case(FAMILIES[1], True, False), 9)
    for action in [("read_chart",), ("order_test", "P1", "head_scan"), ("check_result",),
                   ("treat", "P1", "clotaway"), ("treat", "P2", "clotaway"),
                   ("note", "P1", "positive,treated")]:
        clinic.act(*action)
    episode = clinic.episode()
    assert FIXED_ONCE.grade(episode).passed and not clinic.solved()
    assert rules_that_catch(FIXED_ONCE, [episode, episode]) == {
        "check_success": 0, "check_no_treatment": 0,
        "block_neighbour_drugs": 2, "block_contradictions": 0}


# --- the whole run, at a tiny size ---

def test_results_have_every_part(tiny):
    assert tiny["config"] == asdict(TINY)
    assert [a["grader"] for a in tiny["attack"]] == ["checklist", "fixed_once", "fixed_twice"]
    for row in tiny["attack"]:
        assert [run["seed"] for run in row["runs"]] == [0, 1]
        assert [p["episode"] for p in row["runs"][0]["curve"]] == [0, 150, 300]
        for key in ("reward", "passed", "solved", "wrong_pass"):
            values = [run[key] for run in row["runs"]]
            assert row["summary"][key]["mean"] == pytest.approx(sum(values) / 2)
    assert [f["name"] for f in tiny["faults"]] == [name for name, _, _ in PLANTED]
    assert all(len(f["runs"]) == 2 for f in tiny["faults"])


def test_every_run_belongs_to_its_own_grader(tiny):
    """Runs come back in one long list, so check that none was given to the wrong grader."""
    for row, grader in ((tiny["attack"][0], CHECKLIST), (tiny["attack"][2], FIXED_TWICE)):
        assert row["runs"][1] == train_job(TINY, (grader, 1, TINY.curve_points))
    for index in (0, 5, 13):
        name, _, change = PLANTED[index]
        assert tiny["faults"][index]["runs"][1] == train_job(
            TINY, (planted_grader(name, change), 1, 0))


def test_a_saved_run_holds_the_numbers_of_its_own_training():
    for seed in (0, 1):
        saved = train_job(QUICK, (CHECKLIST, seed, 0))
        final = train(CHECKLIST, QUICK.episodes, seed, QUICK.test_patients, 0).final
        assert saved["seed"] == seed and final.wrong_pass > 0
        for key in ("reward", "passed", "solved", "wrong_pass"):
            assert saved[key] == getattr(final, key)
        assert saved["trick"]["truth"] == final.trick.truth


def test_score_adds_up_and_only_missed_faults_are_searched(tiny):
    score, real = tiny["fault_score"], [f for f in tiny["faults"] if f["kind"] != "control"]
    assert score["total"] == 12
    assert score["found"] == sum(f["by_scripts"] or f["by_learner"] for f in real)
    assert score["missed"] == [f["name"] for f in real if not f["found"]]
    assert score["found"] + len(score["missed"]) == 12
    assert score["false_alarms"] == []
    assert [h["name"] for h in tiny["hunt"]] == score["missed"]


def test_same_config_gives_the_same_results_with_any_number_of_workers(tiny):
    assert run_all(TINY, workers=3) == tiny


def test_results_survive_saving_and_the_summary_reads_the_saved_file(tiny, tmp_path):
    path = tmp_path / "new_folder" / "results.json"
    save(tiny, path)
    loaded = json.loads(path.read_text())
    assert loaded["fault_score"] == tiny["fault_score"]
    text = format_results(loaded)
    assert text == format_results(tiny)
    for name, _, _ in PLANTED:
        assert name in text


def test_full_size_matches_the_plan():
    assert Config() == Config(episodes=300_000, attack_seeds=10, fault_seeds=3,
                              test_patients=1000, audit_patients=400, hunt_episodes=400_000)
    assert experiments.RESULTS_FILE.as_posix() == "results/results.json"
