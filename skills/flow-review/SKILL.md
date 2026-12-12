---
name: flow-review
description: Weekly review of the flow loop - read the measured sessions, verdicts and notes, propose at most 3 changes to prompts, skills or rules, apply only after the user's OK. Run in the flow repo.
disable-model-invocation: true
---
# flow-review (flow; cap: this file ≤35 lines, output ≤ 30 lines)

H="$FLOW_HOME/scripts/flow_hook.py". No subagents. Do not open transcripts: only the report.

1. `python3 "$H" report --days 14`. Lines starting with `REVIEW` are the candidates; the notes are
   the users' and sessions' own lessons.
2. Thresholds (flow ADR 0002): done-when yes-rate ≥ 70%; median context at end < FLOW_CTX_LIMIT;
   tool calls ≤ budget in ≥ half the sessions; sessions closed or judged ≥ 70%.
3. For each REVIEW line (most sessions first, at most 3) read only what can change: the head of the
   flagged prompt in `~/projects/prompts/`, the skill it used, or the `flow.md` section. Propose:
   `evidence (number from the report) → change → file → metric expected to move`.
   Prefer removing or narrowing to adding. Never relax a guard (privacy, git, write scope) as routine.
4. Apply only after the user's OK (AskUserQuestion, recommended first). A new prompt version is a new
   file (`_vN+1`), never an overwrite. Log each applied change: `python3 "$H" note "review: <change>"`.
5. Anything for the public flow repo (flow.md, skills, templates) holds only generic rules: no repo
   names, people, paths under /home, data or results. Propose one commit message; never commit.
