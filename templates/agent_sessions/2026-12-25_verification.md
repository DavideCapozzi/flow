<!-- agent session record (2026-12-25). Facts of one session, to compare with others; not a template and not a rule yet.
Numbers come from the task notifications and from `flow_hook.py now`. "Findings" were not checked again by a second person or agent. -->
# Verification of a statistics web app with subagents

| | |
|---|---|
| Task | read-only review: statistics, interface, bad input files. No code changed |
| Planned | 11 agents (4 statistics, 3 interface, 2 robustness, 2 checkers), at most 4 at once; budget 50 calls in the main session |
| Done | 4 agents; interface and robustness done by the main session; checkers, reconciliation and next prompt not done |
| Main session | 47 calls, context 164k when the third agent reported, 191k at the end, no compaction |
| Outcome | 23 findings on disk (5 wrong number, 11 misleading, 4 friction, 3 style); goal reached in part |

## The agents (all Sonnet, started together, same brief file, one folder each)
| Agent | Subject | Calls (cap 20, stop 30) | Tokens | Minutes | Findings kept / reported |
|---|---|---|---|---|---|
| S1 | unpublished changes, line by line | 28 | 143k | 29 | 3 / 3 |
| S2 | ROC and Youden | 17 | 126k | 5 | 4 / 4 |
| S3 | group comparison | 50 | 173k | 18 | 4 / 5 (one was an accepted difference already in the docs) |
| S4 | same number everywhere, texts | 34 | 167k | 10 | 4 / 4 |

## What worked
- Frozen copy outside the repos, read only, with a build made once: another session committed and published meanwhile, with no conflict.
- One brief file for all (places, how to run, already known, already correct, severity, report format); each task then took 15-25 lines.
- Separate subjects: no duplicate among the four reports.
- Report on disk, 120 words in chat: the messages themselves cost little.
- An independent calculation asked for every number: it closed old open points (interval of the AUC, ANCOVA) as correct, not only as "no bug seen".

## What did not
- The prompt asked for 11 agents, the hook warns above 3: the conflict was found only after the fourth had started. The other 7 roles fell on the main session.
- The main session then did browser tests with screenshots and long outputs, and read two reports whole: this, not the agents, filled the context.
- The call cap is only text: two of four went over it, one by 20 calls.
- The checkers were last in the plan, so they were what got cut. The findings have no second opinion.
- One finding repeated a documented exception although the brief pointed to that section.
- Main and agent roles did not differ in value: the three most serious input errors came from one script of the main session with 32 faulty files.

## To try next time (not proven)
- Agree the number of agents with the limit before writing the prompt: 3 agents with wider subjects, or raise the limit on purpose for that session.
- Give the agents the noisy work (browser, screenshots, many files); keep decisions and merging in the main session.
- Check while finding: each finding comes with a script that fails, and the next session turns it into the test. No separate checkers.
- Paste the accepted exceptions into the brief instead of pointing to them.

## Compare with
templates/golden/parallel-speedup.md: there agents built parts, here they only looked. In both the main session ran out of context first.
