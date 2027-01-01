# RewardRounds

RewardRounds tests whether the grader (the reward function) in a simulated clinic can be
cheated. It asks two questions:

1. Can an agent get a high reward **without** really solving the task? (too easy)
2. Does the grader reject work that is really correct? (too strict)

The clinic is simulated, so it always knows what really happened to the patient. That lets
us compare the truth with the grader's score.

**Status: phase 1, the clinic.** Graders, agents and results come next. There are no results
to report yet. See [JOURNAL.md](JOURNAL.md) for progress.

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
- Reward hacking is a known problem. This project does not claim a new idea.
- No company's grader has been tested.

Built with AI assistance. MIT licence.
