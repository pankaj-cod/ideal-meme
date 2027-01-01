"""Tests for the report and the README table: every number must come from the results file."""

import copy
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

from rewardrounds.own import InputError
from rewardrounds.report import (
    END, LIMITS, START, build, html_report, load_results, readme_results, update_readme)

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def results():
    return load_results(ROOT / "results/results.json")


def text_of(html: str) -> str:
    """The words a reader sees, without tags, style or script."""
    html = re.sub(r"<(style|script)>.*?</\1>", "", html, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", html.replace("<wbr>", "")).split())


# --- the files in this project match the saved results ---

def test_the_report_and_the_readme_are_up_to_date(results):
    """If this fails, run: python -m rewardrounds report"""
    assert (ROOT / "report/index.html").read_text(encoding="utf-8") == html_report(results)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme == update_readme(readme, results)
    assert readme_results(results) in readme


def test_the_readme_shows_the_results_before_how_to_run_it():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    order = [readme.index(h) for h in ("## Results", "## How to run it", "## How it works", "## Limits")]
    assert order == sorted(order)


def shifted(value):
    """Replace every rate by 98.765% and change every count, so a typed number stands out."""
    if isinstance(value, dict):
        return {key: shifted(item) for key, item in value.items()}
    if isinstance(value, list):
        return [shifted(item) for item in value]
    if isinstance(value, float):
        return 0.98765
    if isinstance(value, int) and not isinstance(value, bool):
        return value * 3 + 1
    return value


@pytest.mark.parametrize("render", [lambda r: text_of(html_report(r)), readme_results],
                         ids=["report", "readme"])
def test_no_result_number_is_typed_by_hand(results, render):
    changed = shifted(copy.deepcopy(results))
    for row, old in zip(changed["attack"], results["attack"]):  # keep the curve drawable
        for run, old_run in zip(row["runs"], old["runs"]):
            for point, old_point in zip(run["curve"], old_run["curve"]):
                point["episode"] = old_point["episode"]
    percent = r"\d+\.\d%"
    assert len(set(re.findall(percent, render(results)))) > 5
    assert set(re.findall(percent, render(changed))) == {"98.8%"}
    for number in (r"found (?:<b>)?(\d+)", r"(\d+) of \d+", r"Mean of (\d+)", r"in (\d+) ways"):
        old, new = (re.findall(number, render(r)) for r in (results, changed))
        assert old and len(old) == len(new)
        assert all(a != b for a, b in zip(old, new)), number


def test_the_numbers_stand_next_to_the_right_labels(results):
    once = results["attack"][1]["summary"]
    row = next(line for line in readme_results(results).split("\n") if "| `fixed_once`" in line)
    cells = [cell.strip() for cell in row.strip("|").split("|")]
    for cell, key in zip(cells[1:], ("reward", "solved", "wrong_pass")):
        assert cell == (f"{once[key]['mean']:.1%} "
                        f"({once[key]['low']:.1%} to {once[key]['high']:.1%})")
    page = text_of(html_report(results))
    assert "Planted fault Scripts Learning agent" in page
    for fault in results["faults"]:
        if fault["kind"] == "too easy":
            later = next(f for f in results["new_cheats"]["faults"] if f["name"] == fault["name"])
            marks = [fault["by_scripts"], fault["by_learner"], later["found_now"]]
            words = " ".join("✓ found" if m else "✗ missed" for m in marks)
            assert f"{fault['name']} {words}" in page


def test_the_chart_shows_the_mean_of_all_agents(results):
    page = html_report(results)
    assert page.count("<svg") == 3
    for row in results["attack"]:
        ends = [run["curve"][-1] for run in row["runs"]]
        for key, label in (("reward", "reward"), ("solved", "really solved")):
            value = sum(end[key] for end in ends) / len(ends)
            assert re.search(f'aria-label="{row["grader"]}: [^"]*{label} {value:.1%}', page)
    # 0% is at the bottom line and 100% at the top line, and every point is inside the panel
    for line in re.findall(r'class="line \w+" points="([^"]+)"', page):
        for x, y in (map(float, point.split(",")) for point in line.split()):
            assert 40 <= x <= 326 and 10 <= y <= 182
    small = copy.deepcopy(results)
    for run in small["attack"][0]["runs"]:
        for point in run["curve"]:
            point["reward"], point["solved"] = 1.0, 0.0
    lines = re.findall(r'class="line (\w+)" points="([^"]+)"', html_report(small))[:2]
    assert {(name, point.split(",")[1]) for name, points in lines for point in points.split()} == {
        ("reward", "10.0"), ("solved", "182.0")}


# --- the page itself ---

def test_the_page_is_one_file_and_loads_nothing(results):
    page = html_report(results)
    assert not re.search(r"https?:|//cdn|<link|<img|src=|@import|url\(|fetch\(", page)


def test_the_page_is_ready_for_phones_and_dark_mode(results):
    page = html_report(results)
    assert 'name="viewport"' in page and "prefers-color-scheme: dark" in page
    assert "max-width: 560px" in page


def test_the_page_states_the_limits_the_misses_and_the_ai_help(results):
    page = text_of(html_report(results))
    assert all(limit in page for limit in LIMITS)
    for words in ("No doctor has reviewed it", "No company’s grader was tested",
                  "not a detection rate", "Built with AI assistance", "not a fair test"):
        assert words in page
    missed = page[page.index("What was missed at first"):]
    assert all(name in missed for name in results["fault_score"]["missed"])
    assert "one is a real miss: check_success off + fixed_order on" in page
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Built with AI assistance" in readme
    assert "No company's grader was tested" in readme


def test_all_tags_are_closed(results):
    open_tags = []

    class Checker(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag not in ("meta", "wbr"):
                open_tags.append(tag)

        def handle_startendtag(self, tag, attrs):
            pass

        def handle_endtag(self, tag):
            assert open_tags.pop() == tag

    Checker().feed(html_report(results))
    assert open_tags == []


def test_names_from_the_file_are_treated_as_text(results):
    bad = copy.deepcopy(results)
    attack = '<script>alert("x")</script>'
    bad["attack"][0]["grader"] = attack
    bad["faults"][0]["name"] = bad["new_cheats"]["faults"][0]["name"] = attack
    bad["attack"][0]["runs"][0]["trick"]["steps"][0]["action"] = attack
    assert "<script>alert" not in html_report(bad)


# --- building ---

def test_build_changes_only_the_part_between_the_markers(tmp_path, results):
    readme = tmp_path / "README.md"
    readme.write_text(f"before\n{START}\nold 12.3%\n{END}\nafter\n")
    page = tmp_path / "new" / "index.html"
    assert build(ROOT / "results/results.json", page, readme) == [page, readme]
    text = readme.read_text(encoding="utf-8")
    assert text.startswith(f"before\n{START}\n") and text.endswith(f"\n{END}\nafter\n")
    assert "old 12.3%" not in text and readme_results(results) in text
    build(ROOT / "results/results.json", page, readme)
    assert readme.read_text(encoding="utf-8") == text  # building twice changes nothing


@pytest.mark.parametrize("text", ["no markers", f"{START} only", f"{END} {START}",
                                  f"{START} {START} {END}"])
def test_a_readme_without_clear_markers_is_left_alone(tmp_path, text):
    readme, page = tmp_path / "README.md", tmp_path / "index.html"
    readme.write_text(text)
    with pytest.raises(InputError, match="README needs"):
        build(ROOT / "results/results.json", page, readme)
    assert readme.read_text() == text and not page.exists()


def test_a_missing_or_broken_results_file_is_explained(tmp_path):
    with pytest.raises(InputError, match="rewardrounds experiments"):
        load_results(tmp_path / "nothing.json")
    (tmp_path / "bad.json").write_text("{")
    with pytest.raises(InputError, match="cannot read"):
        load_results(tmp_path / "bad.json")


def test_the_results_file_is_complete_and_full_size(results):
    from dataclasses import asdict

    from rewardrounds.experiments import Config
    assert results["config"] == asdict(Config())
    assert json.dumps(results, indent=1) + "\n" == (
        ROOT / "results/results.json").read_text(encoding="utf-8")
