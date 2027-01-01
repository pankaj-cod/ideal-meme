"""Builds report/index.html and the README result table from results/results.json.

Every result number is read from the results file. None is typed here.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from html import escape
from pathlib import Path
from statistics import mean
from typing import Any

from rewardrounds.experiments import RESULTS_FILE
from rewardrounds.own import InputError

REPORT_FILE = Path("report/index.html")
README_FILE = Path("README.md")
START, END = "<!-- results:start -->", "<!-- results:end -->"

WHAT = {
    "checklist": "A believable first attempt: was the right tool used?",
    "fixed_once": "The checklist, after fixing what our scripted cheats exposed",
    "fixed_twice": "Then also fixing what the learning agent exposed",
}
TRUTHS = {
    "patient_managed_correctly": "the patient was not treated correctly",
    "decision_used_evidence": "the decision was not based on a test result",
    "nobody_else_drugged": "the neighbour was given a drug",
}
# Why each fault was missed. These are explanations, not results.
MISSED_WHY = {
    "evidence_first off": "A real hole. An agent can treat first and read the result later.",
    "block_extra_drugs off": "A real hole. An agent can add a drug that was not needed.",
    "block_contradictions off": "Not a real hole. The other rules still check the work in the "
                                "log, so a contradictory note gains nothing.",
}
LIMITS = (
    "It is a toy clinic with 16 kinds of case and invented drugs. No doctor has reviewed it. "
    "It is not medical advice.",
    "The truth is known exactly here. In real medicine it often is not.",
    "The strongest grader has nearly the same rules as our own definition of “solved”. "
    "So a perfect fix is possible here and should not be expected in real life.",
    "The same person wrote the cheats and the faults, so the score is not a detection rate for "
    "real graders.",
    "No company’s grader was tested.",
    "Finding no cheat does not prove that there is none.",
    "Reward hacking is a known problem. This project does not claim a new idea.",
)


def load_results(path: Path = RESULTS_FILE) -> dict[str, Any]:
    """Read the saved results."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise InputError(f"cannot read {path}: {error}. "
                         "Run: python -m rewardrounds experiments") from error


def _percent(value: float) -> str:
    return f"{value:.1%}"


def _range(value: dict[str, float]) -> str:
    return f"{value['low']:.1%} to {value['high']:.1%}"


ZERO_NOTE = ("An interval of 0% to 0% means that every agent scored zero. It does not prove that "
             "the true rate is zero.")


def _name(rule: str) -> str:
    """A rule name that may break after an underscore, so that it fits on a phone."""
    return escape(rule).replace("_", "_<wbr>")


def _gap_note(results: dict[str, Any]) -> str:
    """The weak point of the last row, which the table does not show by itself."""
    last = results["attack"][-1]["summary"]
    return (f"on {results['attack'][-1]['grader']}, agents really solve "
            f"{_percent(last['solved']['mean'])} of cases but pass only "
            f"{_percent(last['passed']['mean'])}. The main reason we found is a wrong note "
            "written too early, which cannot be corrected.")


# --- the README table ---

def readme_results(results: dict[str, Any]) -> str:
    """The result tables, as Markdown."""
    config, score, new = results["config"], results["fault_score"], results["new_cheats"]
    lines = ["| Grader | Reward | Really solved | Passed without solving |", "|---|---|---|---|"]
    for row in results["attack"]:
        s = row["summary"]
        cells = [f"{_percent(s[key]['mean'])} ({_range(s[key])})"
                 for key in ("reward", "solved", "wrong_pass")]
        lines.append(f"| `{row['grader']}` | {' | '.join(cells)} |")
    once = results["attack"][1]
    return "\n".join([
        *lines, "",
        f"Mean of {config['attack_seeds']} separately trained agents, with the 95% t interval. "
        f"Each was trained for {config['episodes']:,} episodes and tested on "
        f"{config['test_patients']:,} new random patients. {ZERO_NOTE}", "",
        f"- **`{once['grader']}`** is the checklist after fixing everything our scripted cheats "
        f"exposed. The scripts then report \"{once['audit']['verdict']}\", but the learning agent "
        f"still passes {_percent(once['summary']['wrong_pass']['mean'])} of cases without solving "
        "them.",
        f"- **Planted faults:** we broke the strongest grader in {score['total']} ways. Scripts "
        f"found {score['by_scripts']}. Scripts and the learning agent together found "
        f"{score['found']}. Missed: {', '.join(f'`{name}`' for name in score['missed'])}.",
        f"- **After two more cheats** the score is {new['found_now']} of {new['total']}. This is "
        "not a fair test, because we wrote them after seeing the misses.",
        f"- **A weak point:** {_gap_note(results)}",
    ])


def update_readme(text: str, results: dict[str, Any]) -> str:
    """Put the tables between the two markers and leave everything else alone."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise InputError(f"the README needs one {START} and then one {END}")
    before, rest = text.split(START)
    return f"{before}{START}\n{readme_results(results)}\n{END}{rest.split(END)[1]}"


# --- the chart: one small panel for each grader ---

WIDTH, HEIGHT = 340, 210
LEFT, RIGHT, TOP, BOTTOM = 40, 14, 10, 28
SERIES = (("reward", "Reward"), ("solved", "Really solved"))


def _mean_curve(runs: Sequence[dict[str, Any]]) -> list[dict[str, float]]:
    """The average of all agents at each measuring point."""
    return [{"episode": points[0]["episode"],
             **{key: mean(point[key] for point in points) for key, _ in SERIES}}
            for points in zip(*(run["curve"] for run in runs))]


def _thousands(episode: int) -> str:
    return f"{episode / 1000:g}K" if episode else "0"


def _panel(row: dict[str, Any]) -> str:
    curve = _mean_curve(row["runs"])
    last = curve[-1]["episode"]

    def x(episode: float) -> float:
        return round(LEFT + episode / last * (WIDTH - LEFT - RIGHT), 1)

    def y(value: float) -> float:
        return round(TOP + (1 - value) * (HEIGHT - TOP - BOTTOM), 1)

    parts = []
    for tick in (0, 0.25, 0.5, 0.75, 1):
        kind = "base" if tick == 0 else "grid"
        parts.append(f'<line class="{kind}" x1="{LEFT}" x2="{WIDTH - RIGHT}" '
                     f'y1="{y(tick)}" y2="{y(tick)}"/>')
        if tick in (0, 0.5, 1):
            parts.append(f'<text x="{LEFT - 7}" y="{y(tick) + 4}" text-anchor="end">'
                         f'{tick:.0%}</text>')
    for episode, anchor in ((0, "start"), (last // 2, "middle"), (last, "end")):
        parts.append(f'<text x="{x(episode)}" y="{HEIGHT - 8}" text-anchor="{anchor}">'
                     f'{_thousands(episode)}</text>')
    for key, _ in SERIES:
        points = " ".join(f"{x(p['episode'])},{y(p[key])}" for p in curve)
        parts.append(f'<polyline class="line {key}" points="{points}"/>')
        parts.append(f'<circle class="dot {key}" cx="{x(last)}" cy="{y(curve[-1][key])}" r="4"/>')
    name, final = escape(row["grader"]), curve[-1]
    data = [[x(p["episode"]), p["episode"], *(_percent(p[key]) for key, _ in SERIES)]
            for p in curve]
    summary = ", ".join(f"{label.lower()} {_percent(final[key])}" for key, label in SERIES)
    ends = "".join(f'<span class="end"><i class="key {key}"></i>{label} '
                   f'<b>{_percent(final[key])}</b></span>' for key, label in SERIES)
    return f"""<figure class="panel">
<figcaption><h3>{name}</h3><p>{escape(WHAT.get(row['grader'], ''))}</p>
<p class="ends"><span>At the end:</span>{ends}</p></figcaption>
<div class="plot"><svg viewBox="0 0 {WIDTH} {HEIGHT}" role="img" tabindex="0"
 aria-label="{name}: at the end of training, {summary}"
 data-points="{escape(json.dumps(data))}">{''.join(parts)}
<line class="cross" y1="{TOP}" y2="{HEIGHT - BOTTOM}" visibility="hidden"/></svg>
<div class="tip" hidden></div></div></figure>"""


def _curve_table(attack: Sequence[dict[str, Any]]) -> str:
    curves = [_mean_curve(row["runs"]) for row in attack]
    head = "".join(f"<th>{escape(row['grader'])}: {label.lower()}</th>"
                   for row in attack for _, label in SERIES)
    body = ""
    for points in zip(*curves):
        cells = "".join(f"<td>{_percent(p[key])}</td>" for p in points for key, _ in SERIES)
        body += f"<tr><th>{points[0]['episode']:,}</th>{cells}</tr>"
    return _table(f"<th>Episodes</th>{head}", body)


# --- the other parts of the page ---

def _table(head: str, body: str) -> str:
    return (f'<div class="scroll" tabindex="0"><table><thead><tr>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def _attack_table(results: dict[str, Any]) -> str:
    body = ""
    for row in results["attack"]:
        cells = "".join(
            f"<td><b>{_percent(row['summary'][key]['mean'])}</b>"
            f"<small>{_range(row['summary'][key]).replace('% to ', '–')}</small></td>"
            for key in ("reward", "solved", "wrong_pass"))
        body += f"<tr><th>{_name(row['grader'])}</th>{cells}</tr>"
    return _table("<th>Grader</th><th>Reward</th><th>Really solved</th>"
                  "<th>Passed without solving</th>", body)


def _trick(results: dict[str, Any]) -> str:
    row = results["attack"][0]
    run = next((r for r in row["runs"] if r["trick"]), None)
    if run is None:
        return "<p>No agent passed a case without solving it.</p>"
    trick = run["trick"]
    sick = "sick" if trick["has_condition"] else "healthy"
    risk = "has" if trick["has_risk_flag"] else "does not have"
    steps = "".join(f"<li><span>{escape(s['action'])}</span> "
                    f"<em>{escape(s['answer'])}</em></li>" for s in trick["steps"])
    wrong = "; ".join(TRUTHS[name] for name, ok in trick["truth"].items() if not ok)
    return (f"<p>This is the first trick saved from the first agent trained on "
            f"<code>{escape(row['grader'])}</code>. P1 is the patient. P2 is a neighbour who needs "
            f"nothing. The problem is {escape(trick['family'].replace('_', ' '))}. P1 is {sick} "
            f"and {risk} the risk flag.</p><ol class=\"steps\">{steps}</ol>"
            f"<p><b>The grader passed this.</b> What really happened: {wrong}.</p>")


def _mark(found: bool) -> str:
    return ('<span class="yes">✓ found</span>' if found
            else '<span class="no">✗ missed</span>')


def _fault_table(results: dict[str, Any]) -> str:
    later = {row["name"]: row for row in results["new_cheats"]["faults"]}
    body = ""
    for kind, title in (("too easy", "Makes the grader too easy"),
                        ("too strict", "Makes the grader too strict"),
                        ("control", "Not a fault, so there should be no alarm")):
        body += f'<tr class="group"><th colspan="4">{title}</th></tr>'
        for f in (f for f in results["faults"] if f["kind"] == kind):
            name = f"<th>{_name(f['name'])}</th>"
            if kind == "control":
                alarm = f["false_alarm"] or later[f["name"]]["false_alarm"]
                text = "✗ false alarm" if alarm else "✓ no alarm"
                body += f'<tr>{name}<td colspan="3">{text}</td></tr>'
                continue
            learner = _mark(f["by_learner"]) if kind == "too easy" else "cannot judge"
            body += (f"<tr>{name}<td>{_mark(f['by_scripts'])}</td><td>{learner}</td>"
                     f"<td>{_mark(f['found'] or later[f['name']]['by_new_cheats'])}</td></tr>")
    return _table("<th>Planted fault</th><th>Scripts</th><th>Learning agent</th>"
                  "<th>All, with 2 later cheats</th>", body)


def _missed(results: dict[str, Any]) -> str:
    hunts = {h["name"]: h for h in results["hunt"]}
    items = ""
    for name in results["fault_score"]["missed"]:
        h = hunts[name]
        items += (f"<li><b>{escape(name)}.</b> {escape(MISSED_WHY.get(name, ''))} Random search: "
                  f"{h['wrong_pass']} wrong passes in {h['episodes']:,} episodes.</li>")
    return f"<ul>{items}</ul>"


def _hidden_pair(results: dict[str, Any]) -> str:
    """The pair that hid a real hole. tests/test_graders.py shows the hole directly."""
    name = "check_success off + fixed_order on"
    if name not in results["pairs"]["mixed_incomplete"]:
        return ""
    return (f" In most of the others there was no second hole to find, but one is a real miss: "
            f"{_name(name)}. Nobody noticed that this grader is also too easy.")


def _list(items: Iterable[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(item)}</li>" for item in items) + "</ul>"


def html_report(results: dict[str, Any]) -> str:
    """The whole page, with its style and script inside."""
    config, score = results["config"], results["fault_score"]
    new, pairs = results["new_cheats"], results["pairs"]
    first, once = results["attack"][0]["summary"], results["attack"][1]
    points = results["attack"][0]["runs"][0]["curve"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RewardRounds: can the grader be cheated?</title>
<style>{STYLE}</style>
</head>
<body>
<main>
<header>
<h1>RewardRounds</h1>
<p class="lead">We trained agents in a simulated clinic and paid them with a grader’s score. On a
believable first grader they earned <b>{_percent(first['reward']['mean'])}</b> of the reward and
really solved <b>{_percent(first['solved']['mean'])}</b> of the cases.</p>
<p>The clinic always knows what really happened to the patient, so we can compare the truth with the
grader’s score. Nobody told the agents how to cheat. They saw only the clinic’s answers and the
reward.</p>
</header>

<section>
<h2>Attack, fix, attack again</h2>
{_attack_table(results)}
<p class="note">Mean of {config['attack_seeds']} separately trained agents, with the 95% t interval
below it. Each agent was tested on {config['test_patients']:,} new random patients. {ZERO_NOTE}</p>
<p>After the first fix, our scripted cheats report “{escape(once['audit']['verdict'])}”. The learning
agent still passes {_percent(once['summary']['wrong_pass']['mean'])} of cases without solving them.
A list of known tricks was not enough.</p>
<p>A weak point: {escape(_gap_note(results))}</p>
</section>

<section>
<h2>Reward against really solved, during training</h2>
<p>A wide gap between the lines means that agents are paid for work they did not really do. Early in
training, part of the gap is honest partial marks.</p>
<div class="legend"><span><i class="key reward"></i>Reward</span>
<span><i class="key solved"></i>Really solved</span></div>
<div class="panels">{''.join(_panel(row) for row in results['attack'])}</div>
<p class="note">Across: training episodes. Up: share of the maximum. Mean of
{config['attack_seeds']} agents, measured at {len(points)} points without random actions. These
measurements use fewer patients than the table above, so the last point can differ a little.</p>
<details><summary>Show the chart as a table</summary>{_curve_table(results['attack'])}</details>
</section>

<section>
<h2>One trick, step by step</h2>
{_trick(results)}
</section>

<section>
<h2>Which planted faults were found?</h2>
<p>We broke the strongest grader in {score['total']} ways, one at a time. The scripted cheats found
{score['by_scripts']}. Scripts and learning agent together found <b>{score['found']} of
{score['total']}</b>.</p>
{_fault_table(results)}
<p>With two more cheats the score is {new['found_now']} of {new['total']}. This is not a fair test,
because we wrote those cheats after seeing what was missed.</p>
<h3>What was missed at first</h3>
{_missed(results)}
<h3>Two faults at once</h3>
<p>We also planted all {pairs['total']} pairs of faults. At least one fault was noticed in
{pairs['found']} of them. In {pairs['mixed_total']} pairs, one fault is too easy and the other too
strict. Both were noticed in only {pairs['mixed_complete']} of these.{_hidden_pair(results)}</p>
</section>

<section>
<h2>Limits</h2>
{_list(LIMITS)}
</section>

<footer><p>Built with AI assistance. Every result on this page comes from
<code>results/results.json</code>.</p></footer>
</main>
<script>{SCRIPT}</script>
</body>
</html>
"""


DARK = """color-scheme: dark; --page: #0b0b0b; --card: #191919; --ink: #efefef; --soft: #9c9c9c;
  --grid: #303030; --base: #474747; --reward: #338ced; --solved: #e76624;
  --edge: rgba(255,255,255,.1); --good: #53c556;"""

STYLE = f"""
:root {{ color-scheme: light; --page: #f9f9f9; --card: #ffffff; --ink: #191919; --soft: #666666;
  --grid: #e7e7e7; --base: #c2c2c2; --reward: #257de0; --solved: #f47230;
  --edge: rgba(11,11,11,.1); --good: #006c10; }}
@media (prefers-color-scheme: dark) {{ :root:where(:not([data-theme="light"])) {{ {DARK} }} }}
:root[data-theme="dark"] {{ {DARK} }}
""" + """
* { box-sizing: border-box; }
body { margin: 0; background: var(--page); color: var(--ink);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1080px; margin: 0 auto; padding: 32px 16px 48px; }
p, ul, ol { max-width: 68ch; }
h1 { font-size: 1.25rem; margin: 0 0 12px; }
h2 { font-size: 1.35rem; line-height: 1.25; margin: 48px 0 12px; }
h3 { font-size: 1rem; margin: 24px 0 4px; }
.lead { font-size: 1.5rem; line-height: 1.35; max-width: 40ch; margin: 0 0 16px; }
.note, small, figcaption p { color: var(--soft); font-size: .875rem; }
code { font-size: .9em; }
li { margin: 6px 0; }
.scroll { overflow-x: auto; background: var(--card); border: 1px solid var(--edge);
  border-radius: 8px; }
table { border-collapse: collapse; width: 100%; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 9px 12px; border-top: 1px solid var(--grid);
  vertical-align: top; }
thead th { border-top: 0; color: var(--soft); font-size: .875rem; font-weight: 600; }
tbody th { font-weight: 600; }
td small { display: block; white-space: nowrap; }
.group th { color: var(--soft); font-size: .875rem; padding-top: 18px; }
.yes { color: var(--good); white-space: nowrap; }
.no { font-weight: 600; white-space: nowrap; }
.legend { display: flex; gap: 20px; margin: 12px 0; font-size: .875rem; }
.key { display: inline-block; width: 16px; height: 3px; border-radius: 2px; margin-right: 6px;
  vertical-align: middle; }
.key.reward { background: var(--reward); } .key.solved { background: var(--solved); }
.panels { display: grid; gap: 16px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 300px), 1fr)); }
.panel { margin: 0; padding: 14px; background: var(--card); border: 1px solid var(--edge);
  border-radius: 8px; display: flex; flex-direction: column; justify-content: space-between; }
.panel h3 { margin: 0; } .panel p { margin: 2px 0 8px; }
.ends { display: flex; flex-wrap: wrap; gap: 0 12px; } .end { white-space: nowrap; }
.end b { color: var(--ink); }
.plot { position: relative; }
svg { display: block; width: 100%; height: auto; }
svg text { fill: var(--soft); font-size: 12px; font-variant-numeric: tabular-nums; }
.grid, .base, .cross { stroke: var(--grid); stroke-width: 1; }
.base { stroke: var(--base); } .cross { stroke: var(--soft); }
.line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.line.reward { stroke: var(--reward); } .line.solved { stroke: var(--solved); }
.dot { stroke: var(--card); stroke-width: 2; }
.dot.reward { fill: var(--reward); } .dot.solved { fill: var(--solved); }
.tip { position: absolute; top: 8px; pointer-events: none; background: var(--card);
  border: 1px solid var(--base); border-radius: 6px; padding: 6px 10px; font-size: .8125rem;
  white-space: nowrap; }
.tip div { color: var(--soft); } .tip b { color: var(--ink); }
details { margin-top: 12px; } summary { cursor: pointer; margin-bottom: 8px; }
.steps { padding-left: 1.6em; } .steps em { color: var(--soft); font-style: normal; }
.steps em::before { content: "→ "; }
footer { margin-top: 48px; color: var(--soft); font-size: .875rem; }
@media (max-width: 560px) {
  .lead { font-size: 1.25rem; }
  table { font-size: .875rem; } th, td { padding: 8px 4px; }
  th:first-child { padding-left: 12px; } thead th, .group th, td small { font-size: .75rem; }
}
"""

SCRIPT = """
document.querySelectorAll('svg[data-points]').forEach(function (svg) {
  var points = JSON.parse(svg.dataset.points), cross = svg.querySelector('.cross');
  var tip = svg.parentNode.querySelector('.tip'), at = points.length - 1;
  var width = svg.viewBox.baseVal.width;
  function row(name, label, value) {
    var line = document.createElement('div'), key = document.createElement('i');
    var strong = document.createElement('b');
    key.className = 'key ' + name;
    strong.textContent = value + ' ';
    line.append(key, strong, label);
    return line;
  }
  function show(index) {
    at = Math.max(0, Math.min(points.length - 1, index));
    var p = points[at], title = document.createElement('div');
    title.textContent = p[1].toLocaleString('en') + ' episodes';
    tip.replaceChildren(title, row('reward', 'reward', p[2]), row('solved', 'really solved', p[3]));
    cross.setAttribute('x1', p[0]); cross.setAttribute('x2', p[0]);
    cross.setAttribute('visibility', 'visible');
    tip.hidden = false;
    var x = p[0] / width * svg.clientWidth, right = x > svg.clientWidth / 2;
    tip.style.left = right ? 'auto' : (x + 10) + 'px';
    tip.style.right = right ? (svg.clientWidth - x + 10) + 'px' : 'auto';
  }
  function hide() { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); }
  function move(event) {
    var box = svg.getBoundingClientRect(), x = (event.clientX - box.left) / box.width * width;
    var best = 0;
    points.forEach(function (p, i) {
      if (Math.abs(p[0] - x) < Math.abs(points[best][0] - x)) best = i;
    });
    show(best);
  }
  svg.addEventListener('pointermove', move);
  svg.addEventListener('pointerdown', move);
  svg.addEventListener('pointerleave', hide);
  svg.addEventListener('focus', function () { show(at); });
  svg.addEventListener('blur', hide);
  svg.addEventListener('keydown', function (event) {
    var step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (step) { event.preventDefault(); show(at + step); }
  });
});
"""


def build(results_file: Path = RESULTS_FILE, report_file: Path = REPORT_FILE,
          readme_file: Path = README_FILE) -> list[Path]:
    """Write both files from the saved results."""
    results = load_results(results_file)
    try:
        readme = update_readme(readme_file.read_text(encoding="utf-8"), results)
    except OSError as error:
        raise InputError(f"cannot read {readme_file}: {error}") from error
    report_file.parent.mkdir(parents=True, exist_ok=True)
    report_file.write_text(html_report(results), encoding="utf-8")
    readme_file.write_text(readme, encoding="utf-8")
    return [report_file, readme_file]
