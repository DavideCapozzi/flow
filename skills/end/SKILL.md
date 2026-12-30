---
name: end
description: Close a work session in any repo - measure it, judge the done-when by its check, record the units done, update the tracked progress.json (state, next steps, handoff, open decisions), check its privacy, give one git command (add, commit, push) for the user to paste. Installed from the flow repo.
disable-model-invocation: true
---
# end (flow; cap: this file ≤40 lines, output ≤ 20 lines)

F="$FLOW_HOME/scripts" (set by flow's install.sh).

1. Done-when (from the start prompt or the `progress.json` handoff) is the stop rule. Runnable check →
   run it and record, never ask: `python3 "$F/flow_hook.py" verdict latest yes|no --note "<lesson>"`.
   No runnable check → no verdict (commits and rework come from git). `<lesson>`: one generic line
   `evidence (unit) → change`, no data, names or paths; none → no `--note`. It prints `seen before:` and the problem
   is the same → propose a check (test, script, hook) that fails on the error already seen, not another rule (retro due: a candidate; else one closing line, no question).
   Units done: `python3 "$F/flow_hook.py" plan latest --done N`. Another session open in this repo → this session's SID, not `latest`.
2. Measure: `python3 "$F/flow_hook.py" now`. `verify: due (...)` → follow `verify.md` next to this file, before the verdict of step 1;
   `verify: no docs/verify.md` → one closing line proposes it (`templates/verify.md`). `retro: due (...)` → follow `retro.md`; `skip` → nothing.
3. Update `progress.json` (no file → `bash "$F/init.sh" .` first), within the schema limits:
   `updated` today, `phase`, milestone statuses, `next` (≤ 5), `handoff` for the next session (goal,
   `done_when` as a runnable check, `budget` = estimate from `python3 "$F/flow_hook.py" budget`,
   `read`, `skip`; units not done or verdict no → the goal is the next unit; a handoff `/next-prompt`
   wrote this session is kept as it is), `decisions`: add the open questions that are the
   user's to take (≥ 2 options, `answer` null); drop the ones applied this session.
4. Privacy: `gh repo view --json visibility -q .visibility`; then
   `python3 "$F/progress.py" check progress.json` (add `--public` if PUBLIC). Any hit in a public repo →
   reword generically; if the state cannot be told without sensitive detail (patients, lab data,
   unpublished results, people), tell the user the repo should be private. Never change visibility yourself.
5. A repo end skill (e.g. `.claude/skills/session-end/SKILL.md`) adds repo checks: read it by path and run them
   yourself, before step 3, never ask the user to type it; do not duplicate state that
   `progress.json` now holds. Scratch notes go to `_agent/` (gitignored).
6. Give, never run: ONE code block, pasteable from any folder, replacing the bare commit message; the commit alone on its
   line, one blank line above and below: `cd <repo> && git add <paths> &&`, blank, `git commit -m '<message>' &&`, blank, `git push`.
   - `<paths>`: explicit, from `git status --porcelain -uall`, never `-A` or `.`: all tracked changes, `progress.json`
     and the untracked files that belong to the project. Leave out secrets, data, generated outputs, scratch and
     files > 5 MB; PUBLIC repo → read each untracked file first. Name what is left out in one line, with the reason.
   - `<message>`: one line `type(scope): description` for all of it, no `'` inside.
   - Remote ahead → `git pull --rebase` before the push; no upstream → `git push -u origin HEAD`; no remote → no
     push. Nothing to commit → say so, no block.
7. Last line: "Next: open a new session and type /start". If the next session changes direction or takes
   decisions and no prompt was written this session, suggest `/next-prompt <goals>` before closing.
