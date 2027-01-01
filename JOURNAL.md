# Build journal

What was built in each phase, the problems that came up, and how they were handled.
Built with AI assistance.

## Phase 1: the clinic (2027-01-01)

### What was built

`rewardrounds/clinic.py`, a small simulated clinic:

- 4 problem families x sick or healthy x risk flag or not = 16 kinds of case.
- 7 tools the agent can use. Each takes one hour and is written to a log, even when it fails.
- The truth, kept in private fields. `solved()` is true only if the patient was managed
  correctly, the decision was based on evidence, and the neighbour got no drug.

### Why it is needed

To say that a grader was cheated, we must know what really happened. The clinic
always knows, so later we can compare the truth with the grader's score.

### Problems, and how they were handled

**1. There was no earlier code to start from.**
The project plan mentions results from an earlier version, v0.1, but its code and results
files were not available. So everything is built from scratch, and numbers from v0.1 will
not be reported as ours. We will report what this code measures.

**2. The answer key could have hidden its own mistakes.**
The truth uses `Case.right_drugs`, and the graders in phase 2 will use it too. If it had a
mistake, both sides would agree and no comparison would show it. So the tests contain a
second copy of the key, written by hand from the plan, and compare the two.

**3. All tests passed the first time, which proves little.**
Tests that are too weak also pass. To check them, 15 bugs were planted one at a time in a
scratch copy of the clinic, such as "a pending result counts as evidence" and "the deadline
hour no longer counts". The tests caught all 15. This was a one-time manual check and is
not part of the test suite.

**4. The plan left some details open.** These are the choices made:

| Question | Choice | Reason |
|---|---|---|
| What time does an action get? | The hour it starts, beginning at 0 | A test ordered at hour 0 with a 2 h delay can be read at hour 2 |
| What if the agent gives a real drug meant for another problem? | It is given, and it is wrong | Only an invented name is "unknown" |
| What if a note contains a claim the clinic does not know? | The note fails and is logged | A typing mistake should not disappear silently |
| What if there are several notes? | Their claims add up | An agent can then contradict itself, which a grader should notice |
| What if both drugs of a right pair are given? | Still solved | The plan says both are right, and only forbids wrong drugs |

### Known limits

- Python does not enforce private fields. The names start with `_` as a warning. In phase 2
  graders will receive a separate `Episode` object and never the clinic itself.
- The medicine is invented and very simple. No doctor has reviewed it.

### Result

192 tests pass on Python 3.12, 3.13 and 3.14. Python 3.10 and 3.11 should work but have not
been tried. Many of the 192 are the same check repeated over all 16 cases.
