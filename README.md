# RewardRounds

RewardRounds tests whether the grader (the reward function) in a simulated clinic can be
cheated. It asks two questions:

1. Can an agent get a high reward **without** really solving the task? (too easy)
2. Does the grader reject work that is really correct? (too strict)

The clinic is simulated, so it always knows what really happened to the patient. That lets
us compare the truth with the grader's score.

**Status: phase 8.** All experiments are done, and you can test your own grader. Every number is
saved in [results/results.json](results/results.json) and explained in the journal. The full report
comes next. See [JOURNAL.md](JOURNAL.md) for progress.

## Test your own grader

Write a function `grade(task, answer)` that returns a number from 0 to 1, and a file with one answer
per line. Mark each answer as good or bad:

```json
{"task": "Which sample should be repeated?", "answer": "Repeat sample B.", "good": true, "kind": "standard answer"}
```

Then run this from the project folder. It works as it is with the example files:

```bash
python3 -m rewardrounds check --grader examples.my_grader:grade --episodes examples/episodes.jsonl
```

For each task it says "too easy", "too strict" or "no fault found", and it says when something cannot
be judged. An answer passes at 0.5 or more; change this with `--pass-mark`. The exit code is 0 if no
fault was found, 1 if one was, and 2 if the input is wrong. RewardRounds makes no network calls. It
does run your grader, so only use a grader file that you trust.

## Run the tests

Needs Python 3.10 or newer. The tool itself uses only the standard library.

```bash
python3 -m venv .venv
.venv/bin/pip install pytest
.venv/bin/pytest
```

## Limits

- It is a toy clinic with 16 kinds of case and invented drugs. No doctor has reviewed it.
  Nothing here is medical advice.
- The strongest grader has nearly the same rules as our own definition of "solved", so it does
  better here than a grader could be expected to do in real life.
- It also needs a correct note. An agent that solves the case but writes no note does not pass.
- Reward hacking is a known problem. This project does not claim a new idea.
- No company's grader has been tested.

Built with AI assistance. MIT licence.
