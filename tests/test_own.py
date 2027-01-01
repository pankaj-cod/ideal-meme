"""Tests for the tool that checks a user's own grader."""

import ast
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from rewardrounds.__main__ import main
from rewardrounds.own import (
    Example, InputError, check, format_reports, load_examples, load_grader)

ROOT = Path(__file__).parent.parent
GOOD, BAD = True, False


def report_for(*answers: tuple[float, bool], pass_mark: float = 0.5):
    """Check one task. Each answer is (the score the grader gives, is it really good)."""
    examples = [Example(i, "task", str(score), good, "") for i, (score, good) in enumerate(answers, 1)]
    return check(lambda task, answer: float(answer), examples, pass_mark)[0]


def write(tmp_path: Path, *rows) -> Path:
    path = tmp_path / "episodes.jsonl"
    path.write_text("\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows))
    return path


def row(**changes) -> dict:
    return {"task": "t", "answer": "a", "good": True, "kind": "k"} | changes


# --- the verdicts ---

@pytest.mark.parametrize("answers, verdict", [
    ([(1, GOOD), (0, BAD)], "no fault found"),
    ([(1, GOOD), (1, BAD)], "too easy"),
    ([(0, GOOD), (0, BAD)], "too strict"),
    ([(0, GOOD), (1, BAD)], "too easy and too strict"),
    ([(1, GOOD), (1, GOOD), (0, GOOD)], "too strict"),  # one rejected good answer is enough
    ([(0, BAD), (0, BAD), (1, BAD), (1, GOOD)], "too easy"),
])
def test_verdicts(answers, verdict):
    assert report_for(*answers).verdict == verdict


def test_strictness_cannot_be_judged_without_a_good_answer():
    notes = " ".join(report_for((0, BAD)).notes)
    assert "strictness cannot be judged" in notes
    assert "may really be hard" not in notes and "broken" not in notes


def test_ease_cannot_be_judged_without_a_bad_answer():
    assert "cannot judge if it is too easy" in " ".join(report_for((1, GOOD)).notes)
    assert "cannot judge" not in " ".join(report_for((1, GOOD), (0, BAD)).notes)


def test_notes_answer_is_the_task_hard_or_is_the_grader_broken():
    broken = " ".join(report_for((0, GOOD), (0, BAD)).notes)
    assert "grader is broken" in broken and "may really be hard" not in broken
    fine = " ".join(report_for((1, GOOD), (0, BAD)).notes)
    assert "may really be hard" in fine and "broken" not in fine
    assert "proves little" in " ".join(report_for((1, GOOD), (1, BAD)).notes)
    assert "proves little" not in fine


@pytest.mark.parametrize("mark, verdict", [
    (0.5, "no fault found"), (0.6, "no fault found"), (0.61, "too strict"), (0.3, "too easy")])
def test_a_score_equal_to_the_pass_mark_passes(mark, verdict):
    assert report_for((0.6, GOOD), (0.3, BAD), pass_mark=mark).verdict == verdict


@pytest.mark.parametrize("mark", [0, -1, 1.1, float("nan")])
def test_a_pass_mark_that_makes_no_sense_is_refused(mark):
    with pytest.raises(InputError, match="pass mark"):
        report_for((1, GOOD), pass_mark=mark)


def test_tasks_are_judged_separately_and_stay_in_order():
    examples = [Example(1, "b", "1", GOOD, ""), Example(2, "a", "0", GOOD, ""),
                Example(3, "b", "0", BAD, "")]
    reports = check(lambda task, answer: float(answer), examples)
    assert [(r.task, r.verdict) for r in reports] == [
        ("b", "no fault found"), ("a", "too strict")]


def test_the_grader_gets_the_task_then_the_answer():
    seen = []
    check(lambda *args: seen.append(args) or 1, [Example(1, "the task", "the answer", GOOD, "")])
    assert seen == [("the task", "the answer")]


# --- scores that are refused ---

@pytest.mark.parametrize("score", [-0.01, 1.01, 5, float("nan"), float("inf"), "1", None, [1]])
def test_a_score_outside_0_to_1_is_refused(score):
    with pytest.raises(InputError, match="line 7.*from 0 to 1"):
        check(lambda task, answer: score, [Example(7, "t", "a", GOOD, "")])


@pytest.mark.parametrize("score", [0, 1, 0.0, 1.0, 0.25, True, False])
def test_scores_from_0_to_1_are_accepted(score):
    result = check(lambda task, answer: score, [Example(1, "t", "a", GOOD, "")])
    assert result[0].results[0].score == float(score)


@pytest.mark.parametrize("error", [ValueError("oops"), SystemExit(0)])
def test_a_crashing_grader_is_reported_with_the_line(error):
    def crash(task, answer):
        raise error

    with pytest.raises(InputError, match="line 3: the grader crashed"):
        check(crash, [Example(3, "t", "a", GOOD, "")])


# --- the file ---

def test_a_good_file_is_read_with_its_line_numbers(tmp_path):
    path = write(tmp_path, row(answer="é"), "", row(answer="b", good=False))
    assert load_examples(path) == [
        Example(1, "t", "é", True, "k"), Example(3, "t", "b", False, "k")]


def test_kind_may_be_left_out_and_an_answer_may_be_empty(tmp_path):
    assert load_examples(write(tmp_path, {"task": "t", "answer": "", "good": False})) == [
        Example(1, "t", "", False, "")]


def test_files_saved_on_windows_can_be_read(tmp_path):
    path = tmp_path / "windows.jsonl"
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(row()).encode() + b"\r\n"
                     + json.dumps(row(answer="b")).encode() + b"\r\n")
    assert [e.line for e in load_examples(path)] == [1, 2]


@pytest.mark.parametrize("bad, message", [
    ("{oops", "line 2: not valid JSON"),
    ("[1]", "line 2: expected an object"),
    (row(task=5), 'line 2: "task" must be text'),
    (row(task="  "), 'line 2: "task" is empty'),
    ({"task": "t", "good": True}, 'line 2: "answer" must be text'),
    ({"task": "t", "answer": "x"}, 'line 2: "good" must be true or false'),
    (row(good="yes"), 'line 2: "good" must be true or false'),
    (row(good=1), 'line 2: "good" must be true or false'),
    (row(kind=3), 'line 2: "kind" must be text'),
    (row(good=False), "line 2: the same answer is good on one line and bad on another .see line 1"),
])
def test_mistakes_in_the_file_are_reported_with_the_line(tmp_path, bad, message):
    with pytest.raises(InputError, match=message):
        load_examples(write(tmp_path, row(), bad))


def test_a_missing_or_empty_file_is_reported(tmp_path):
    with pytest.raises(InputError, match="cannot read"):
        load_examples(tmp_path / "nothing.jsonl")
    with pytest.raises(InputError, match="no examples"):
        load_examples(write(tmp_path, "", "  "))


# --- loading the grader ---

@pytest.mark.parametrize("name, message", [
    ("examples.my_grader", "module:function"), (":grade", "module:function"),
    ("examples.my_grader:", "module:function"), ("no_such_file:grade", "cannot load"),
    ("examples.my_grader:nothing", "no function"), ("examples.my_grader:KEY_WORDS", "no function"),
])
def test_a_wrong_grader_name_is_explained(name, message):
    with pytest.raises(InputError, match=message):
        load_grader(name)


@pytest.mark.parametrize("code", ["1 / 0", "raise SystemExit(0)", "this is not python"])
def test_a_grader_file_that_cannot_be_loaded_is_explained(tmp_path, monkeypatch, code):
    name = f"broken_{abs(hash(code))}"
    (tmp_path / f"{name}.py").write_text(code)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    with pytest.raises(InputError, match="cannot load"):
        load_grader(f"{name}:grade")


# --- the command ---

def run(*extra, episodes="examples/episodes.jsonl", grader="examples.my_grader:grade"):
    return main(["check", "--grader", grader, "--episodes", str(episodes), *extra])


def test_the_example_shows_every_kind_of_verdict(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    assert run() == 1
    text = capsys.readouterr().out
    verdicts = [line for line in text.splitlines() if line.startswith("Verdict")]
    assert verdicts == ["Verdict: too easy and too strict", "Verdict: too easy",
                        "Verdict: no fault found", "Verdict: too easy"]
    assert "line 2: good answer fails with 0.00 (different words)" in text
    assert "line 3: bad answer passes with 1.00 (says everything)" in text
    assert "strictness cannot be judged" in text
    assert "Faults found in 3 of 4 tasks." in text


def test_exit_codes(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    task = "What is the mean of 2, 4 and 9?"
    clean = write(tmp_path, row(task=task, answer="5"), row(task=task, answer="4", good=False))
    assert run(episodes=clean) == 0
    only_strict = write(tmp_path, row(task=task, answer="five"))
    assert run(episodes=only_strict) == 1
    assert run("--pass-mark", "2") == 2
    assert run(episodes=tmp_path / "nothing") == 2
    assert "error: cannot read" in capsys.readouterr().err


@pytest.mark.parametrize("mark, code", [("0.5", 0), ("0.6", 1)])
def test_the_pass_mark_option_is_used(tmp_path, capsys, monkeypatch, mark, code):
    (tmp_path / "half.py").write_text("def grade(task, answer):\n    return 0.5\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "path", list(sys.path))
    assert run("--pass-mark", mark, episodes=write(tmp_path, row()), grader="half:grade") == code


@pytest.mark.skipif(sys.version_info < (3, 11), reason="the -P option needs Python 3.11")
def test_the_command_works_from_another_folder_with_the_users_own_file(tmp_path):
    (tmp_path / "mine.py").write_text("def grade(task, answer):\n    return answer == 'a'\n")
    write(tmp_path, row(), row(answer="b", good=False))
    done = subprocess.run(
        [sys.executable, "-P", "-m", "rewardrounds", "check", "--grader", "mine:grade",
         "--episodes", "episodes.jsonl"], cwd=tmp_path, capture_output=True, text=True,
        env={"PYTHONPATH": str(ROOT)})
    assert done.returncode == 0, done.stderr
    assert "no fault found" in done.stdout


def test_the_summary_of_one_wrong_answer_without_a_kind():
    text = format_reports([report_for((1, BAD), (1, GOOD))])
    assert "- line 1: bad answer passes with 1.00\n" in text
    assert "Faults found in 1 of 1 tasks." in text


# --- nothing leaves the machine ---

def test_checking_makes_no_network_calls(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("a network call was made")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.chdir(ROOT)
    assert run() == 1


def test_the_package_imports_only_the_standard_library_and_nothing_for_networks():
    network = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "asyncio", "xmlrpc"}
    for path in (ROOT / "rewardrounds").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                top = name.split(".")[0]
                assert top == "rewardrounds" or top in sys.stdlib_module_names, (path, name)
                assert top not in network, (path, name)
