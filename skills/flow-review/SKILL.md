---
name: flow-review
description: Review of the flow loop when the start hook says "review ready" - read the measured sessions, outcomes, sizing and notes, propose at most 3 changes to prompts, skills, rules or fixed thresholds, apply only after the user's OK. Run in the flow repo.
disable-model-invocation: true
---
# flow-review (flow; cap: this file ≤40 lines, output ≤ 30 lines)

H="$FLOW_HOME/scripts/flow_hook.py". No subagents. Do not open transcripts: only the report.

1. `python3 "$H" report --days 14`. Only `## adopted` counts: its `REVIEW` lines are the candidates;
   `## other` is context (repos not in the loop). Notes are the sessions' own lessons.
2. Thresholds (ADR 0004, constants in `flow_hook.py`): done by check ≥ 70%; committed ≥ 50% and
   reworked ≤ 25% (≥ 4 known); median context at end < FLOW_CTX_LIMIT; closed or judged ≥ 70%.
   Sizing line: ctx within plan ≥ 70% of planned sessions, else retune `SIZES`; delegation: compare
   committed/reworked of sessions with and without subagents before widening or narrowing the rule.
   The call budget is an estimate, never a threshold. Lessons (ADR 0005): retro candidates applied
   ≥ 30% (`LESSON_ACCEPT_MIN`, ≥ 4 candidates); below → narrow the retro trigger or the destinations.
   Changes (ADR 0006), before proposing new ones: for each `JUDGE` line under `## changes` propose a verdict: better → keep;
   worse → revert; same → merge into another rule or revert, unless it costs no text or call. Trust with/without over
   before/after when both sides have ≥ 5. Then together: the version against the previous one on done, reworked, context, calls
   (≥ 15 sessions each). Before/after only: the tasks differ, say so.
   Overlaps: read `flow.md` §1-§5 and `templates/prompt.md` once; propose merging or removing at least one rule that repeats or
   contradicts another. `friction:` notes on the same problem from ≥ 2 sessions are candidates too.
3. For each REVIEW line (most sessions first, at most 3) read only what can change: the head of the
   flagged prompt in `~/projects/prompts/`, the skill it used, or the `flow.md` section. Propose:
   `evidence (number from the report) → change → file → metric expected to move`.
   Prefer removing or narrowing to adding; give new changes different metrics, so each can be judged. Never relax a guard (privacy, git, write scope) as routine.
4. Apply only after the user's OK (AskUserQuestion, recommended first). A new prompt version is a new
   file (`_vN+1`), never an overwrite. Log each applied change: `python3 "$H" note "review: <change>"`; raise the
   version in `flow.md`, then `change add "<change>" --metric M [--used-if REGEX]`; verdicts: `change judge ID keep|revert|merge --why`.
5. Anything for the public flow repo (flow.md, skills, templates) holds only generic rules: no repo
   names, people, paths under /home, data or results. Propose one commit message; never commit.
