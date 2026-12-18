---
name: end
description: Close a work session in any repo - measure it, judge the done-when with the user, update the tracked progress.json (state, next steps, handoff, open decisions), check its privacy, propose one commit message. Installed from the flow repo.
disable-model-invocation: true
---
# end (flow; cap: this file ≤40 lines, output ≤ 20 lines)

F="$FLOW_HOME/scripts" (set by flow's install.sh).

1. Measure: `python3 "$F/flow_hook.py" now` (calls vs budget, context, interrupts, compactions).
2. Done-when: from the start prompt or `progress.json` `handoff`. Run its check.
   - Clear pass or fail → record it without asking and say so in one line (the user may correct it):
     `python3 "$F/flow_hook.py" verdict latest yes|no --by check --note "<lesson>"`.
   - No runnable check, part met, or a judgement call → ONE AskUserQuestion yes / partial / no, evidence
     first, then the same command with `--by user`.
   `<lesson>`: one generic line `evidence (unit) → change` about the workflow, never data or results, no
   names or paths; none → no `--note`.
3. Update `progress.json` (no file → `bash "$F/init.sh" .` first), within the schema limits:
   `updated` today, `phase`, milestone statuses, `next` (≤ 5), `handoff` for the next session (goal,
   `done_when` as a runnable check, `budget` from `python3 "$F/flow_hook.py" budget` (lower only if the
   next goal is clearly smaller, and say why),
   `read`, `skip`; verdict partial/no → narrow the goal; a handoff `/next-prompt` wrote this session
   is kept as it is), `decisions`: add the open questions that are the
   user's to take (≥ 2 options, `answer` null); drop the ones applied this session.
4. Privacy: `gh repo view --json visibility -q .visibility`; then
   `python3 "$F/progress.py" check progress.json` (add `--public` if PUBLIC). Any hit in a public repo →
   reword generically; if the state cannot be told without sensitive detail (patients, lab data,
   unpublished results, people), tell the user the repo should be private. Never change visibility yourself.
5. A repo end skill (e.g. `session-end`) adds repo checks: run them; do not duplicate state that
   `progress.json` now holds. Scratch notes go to `_agent/` (gitignored).
6. Propose, never run: ONE commit message, one line `type(scope): description`, for all uncommitted tracked
   changes, `progress.json` included. If the next session may run on the other machine: remind to push.
7. Last line: "Next: open a new session and type /start". If the next session changes direction or takes
   decisions and no prompt was written this session, suggest `/next-prompt <goals>` before closing.
