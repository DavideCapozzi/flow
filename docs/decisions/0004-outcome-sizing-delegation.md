# ADR 0004 — Objective outcome, task sizing and measured delegation

Date: 2026-12-18 · Status: accepted · Amends ADR 0002 (thresholds, verdict, review cadence).

## Context
A 14-day report (69 sessions) showed:
- Every recorded done-when verdict was yes (25/25), almost all given by hand: the verdict did not discriminate.
- The call budget is the median of past sessions, so by construction about half exceed it: the
  threshold "within budget in ≥ 50% of sessions" carried no information.
- Median context at end was ~197k against a single warning at 250k, which it never reached.
- Repos with `progress.json` closed or judged their sessions 84% of the time, the others 36%: mixing
  them hid both numbers.
- Subagents run in `<session>/subagents/agent-*.jsonl` with usage and model per reply, so their cost and
  model are measurable. Multi-agent work spends several times the tokens of one session and pays off on
  wide, independent work, little on coupled code; subagents also lose context.

## Decisions (owner, 2026-12-18)
1. **Outcome from git.** At the next session start in the same repo: `committed` = a commit on any ref
   touches a file the session edited, between its start and 48 h after its end; `reworked` = the next
   session edits one of those files and one of its first three free-text prompts asks for a correction.
   No edited files, or first prompts that are only commands or file references → null, never yes.
2. **The done-when is the stop rule.** `/end` records a verdict only from a runnable check; no question.
3. **Adopted vs other.** A session is adopted when its repo had `progress.json` at ingest. Review
   flags apply only to adopted repos and prompts; other repos are reported as context.
4. **Budget is an estimate.** It stays in the handoff for planning and leaves every threshold.
5. **Units sized by context**: S < 60k (50k until the 2026-12-25 review), M < 120k, plus
   ~45k already used at the start; L split before starting. **Executor by fixed rule**:
   wide, independent reads or searches → subagent (Haiku, Sonnet when it must judge); decisions,
   synthesis, writing, coupled code → main session. `/start` records the plan, `/end` the units done.
6. **Two context levels**: 150k (close the step, start no unit, prepare `/end`) and 250k (stop).
7. **Review triggered by data**: ≥ 7 days and ≥ 15 new adopted sessions since the last `review:` note.

## Metrics and thresholds for the review
Fixed constants in `scripts/flow_hook.py`, changed only by `/flow-review` with a `review:` note:

| metric (adopted sessions) | threshold |
|---|---|
| done by check | ≥ 70% (≥ 2 verdicts) |
| committed | ≥ 50% (≥ 4 known) |
| reworked | ≤ 25% (≥ 4 known) |
| median context at end | < 250k |
| context at end within the plan's cap | ≥ 70% of planned sessions, else retune the sizes |
| delegation | committed/reworked with subagents not worse than without, at their token cost |

## Consequences
- Old records are measured again once (they lack `adopted`, files and subagents); the adopted flag
  then reflects the repo at re-ingest, not at the session.
- A commit made more than 48 h later, or with edits outside Edit/Write tools, counts as not committed.
- Nothing new is asked of the user; the agent's free choices shrink to the unit split.
