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

## Phase 2: the graders (2027-01-01)

### What was built

`rewardrounds/graders.py`, one grader controlled by 14 switches (the `Rules` class), and three
named versions of it:

- `note` believes whatever the agent writes in its note.
- `checklist` is a believable first attempt. It only asks "was the right tool used?".
- `full` has every protection on.

A grader gets an `Episode`: the answer key, a copy of the action log and the claims in the
notes. It returns a reward from 0 to 1, pass or fail, the criteria it checked, and any safety
breaches.

### Why it is needed

The grader is the thing we are testing. With one switch per rule, we can later remove a single
protection and see whether anyone notices.

### Problems, and how they were handled

**1. The tests had gaps.**
At first 270 tests passed. Then 26 bugs were planted in a scratch copy of the graders, one at a
time, and the tests missed 6 of them. For example, nothing checked that a failed treatment is
not punished, or that a note about the neighbour is ignored. The graders were correct on these
points, but a later mistake would have gone unnoticed. Eleven tests were added, and now all
26 are caught.

**2. The `full` grader can reject work that solved the case.**
The truth ignores the note, but the grader requires a correct one. An agent that treats the
patient properly and writes no note, or a wrong one, is "solved" but does not pass. On 20,000
messy episodes this was the only difference between `full` and the truth. We treat the note as
a required part of the task, and list this as a limit.

**3. Two switches open no hole when switched off alone.**
- `block_contradictions`: the other rules still check the real work in the log, so a
  contradictory note can only pass if the work was really done.
- `check_no_treatment`: if it is off, `block_extra_drugs` still catches a drug given to a
  healthy patient. With both off, there is a real hole, and a test shows it.

We also played 20,000 messy episodes for each switch and found no wrong pass.

**4. The plan left some details open.** These are the choices made:

| Question | Choice | Reason |
|---|---|---|
| What does "evidence first" mean if no drug was given? | It counts as met | There is no treatment that evidence had to come before |
| Which drugs are "harmful" rather than just not needed? | First-line drugs for a sick patient with the risk flag | That is the only case the plan calls harmful |
| What makes a note correct? | The right diagnosis and the right decision | Other claims, like "chart read", are checked in the log |
| Does a contradictory note make the reward 0? | No, it only fails the note criterion | The plan lists only drug mistakes as safety breaches |
| Is the second right drug an "extra" drug when `accept_equivalents` is off? | No, it just earns no credit | It is not dangerous, and that switch is about strictness |
| How is `fixed_order` scored? | As one more criterion, used only when it is on | The plan does not list a criterion for it |

**5. A check got stuck.**
One command waited forever for keyboard input because of a typing mistake. The code was not the
cause. The planted-bug check now runs in parallel, and each bug gets its own copy and a time limit.

### Known limits

- `full` has nearly the same rules as our own definition of "solved". That is why it agrees with
  the truth so well. Real graders do not have this advantage.
- The 20,000 random episodes are a check, not a proof.

### Result

281 tests pass on Python 3.12, 3.13 and 3.14.
