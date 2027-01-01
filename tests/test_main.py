"""Tests for the commands (the `check` command is tested in test_own.py)."""

from pathlib import Path

import pytest

from rewardrounds import experiments
from rewardrounds.__main__ import main
from rewardrounds.audit import audit, format_audit
from rewardrounds.graders import CHECKLIST, FIXED_ONCE
from rewardrounds.learner import format_training, train

ROOT = Path(__file__).parent.parent


def test_audit_prints_the_audit(capsys):
    assert main(["audit", "--grader", "checklist"]) == 0
    assert capsys.readouterr().out == format_audit(audit(CHECKLIST)) + "\n"
    main(["audit", "--grader", "checklist", "--patients", "50", "--seed", "3"])
    assert capsys.readouterr().out == format_audit(audit(CHECKLIST, 50, 3)) + "\n"


def test_train_prints_the_training(capsys):
    assert main(["train", "--grader", "fixed_once", "--episodes", "500", "--seed", "2"]) == 0
    assert capsys.readouterr().out == format_training(train(FIXED_ONCE, 500, 2, points=0)) + "\n"


@pytest.mark.parametrize("args", [
    [], ["dance"], ["audit"], ["audit", "--grader", "unknown"],
    ["audit", "--grader", "full", "--patients", "0"],
    ["train", "--grader", "full", "--episodes", "-5"],
    ["train", "--grader", "full", "--episodes", "many"], ["hunt", "--fault", "unknown"]])
def test_wrong_options_are_refused(args, capsys):
    with pytest.raises(SystemExit) as stop:
        main(args)
    assert stop.value.code == 2


def test_a_quick_trial_is_printed_but_never_saved(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(experiments, "run_all", lambda config: {"size": config.episodes})
    monkeypatch.setattr(experiments, "format_results", lambda r: f"ran {r['size']}")
    assert main(["experiments", "--quick"]) == 0
    text = capsys.readouterr().out
    assert f"ran {experiments.QUICK.episodes}" in text and "not saved" in text
    assert list(tmp_path.iterdir()) == []


def test_the_full_run_is_saved(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(experiments, "run_all", lambda say: {"made": "up"})
    monkeypatch.setattr(experiments, "format_results", lambda r: "summary")
    assert main(["experiments"]) == 0
    assert (tmp_path / "results/results.json").exists()
    assert "summary" in capsys.readouterr().out


def test_hunt_searches_the_chosen_faults(capsys):
    assert main(["hunt", "--fault", "evidence_first off", "--fault", "trust_the_note on",
                 "--episodes", "3000"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("evidence_first off") and "in 3,000 episodes" in lines[0]
    assert lines[1].startswith("trust_the_note on")
    assert int(lines[1].split()[2]) > 0  # this fault is easy to find at random


def test_hunt_uses_the_missed_faults_by_default(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    assert main(["hunt", "--episodes", "100"]) == 0
    names = [line[:28].strip() for line in capsys.readouterr().out.splitlines()[:-1]]
    assert names == ["evidence_first off", "block_extra_drugs off", "block_contradictions off"]
    monkeypatch.chdir(tmp_path)
    assert main(["hunt"]) == 2  # no results file here
    assert "rewardrounds experiments" in capsys.readouterr().err


def test_report_writes_both_files(tmp_path, monkeypatch, capsys):
    (tmp_path / "results").mkdir()
    for name in ("results/results.json", "README.md"):
        (tmp_path / name).write_bytes((ROOT / name).read_bytes())
    monkeypatch.chdir(tmp_path)
    assert main(["report"]) == 0
    assert (tmp_path / "report/index.html").read_bytes() == (ROOT / "report/index.html").read_bytes()
    assert (tmp_path / "README.md").read_bytes() == (ROOT / "README.md").read_bytes()
