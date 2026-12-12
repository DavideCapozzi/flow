---
name: end
description: Close a work session in any repo - measure it, judge the done-when with the user, write the next-session prompt, note one workflow lesson, propose one commit message. Installed from the flow repo.
disable-model-invocation: true
---
# end (flow; cap: this file ≤40 lines, output ≤ 20 lines)

H="$FLOW_HOME/scripts/flow_hook.py" (FLOW_HOME is set by flow's install.sh; default `~/projects/flow`).

1. Measure: `python3 "$H" now`. It prints tool calls vs budget, context, interrupts, compactions.
2. Done-when: find it in the session's start prompt or `_agent/NEXT_SESSION.md`. Run its check
   (test, `ls`, `grep -c`), then ask ONE AskUserQuestion: "done-when met?" with yes / partial / no,
   your evidence-based answer first. Record: `python3 "$H" verdict latest <answer> --note "<lesson>"`.
   `<lesson>`: one generic line, `evidence (unit) → change`, about the workflow (prompt, skill, budget,
   context), never about data or results; no names, no paths, no unpublished findings. None → omit `--note`.
3. If this repo has its own end skill (e.g. `session-end`), run it now for the state files and stop
   after it; otherwise:
   - `_agent/STATUS.md` (≤ 40 lines): phase, done, open questions (owner, date), next 3 actions.
   - `_agent/NEXT_SESSION.md` (≤ 60 lines), overwritten, from `$FLOW_HOME/templates/prompt.md`:
     goal, done-when as a runnable check, budget = calls this step should take (this session's
     figure from step 1 is the reference), context pointers, what to skip. Verdict partial/no →
     narrow the goal, do not repeat it.
   - `_agent/` must be gitignored: `git check-ignore -q _agent/ || echo '_agent/' >> .gitignore`.
4. Propose, never run: ONE commit message, one line `type(scope): description`, for all uncommitted
   tracked changes (`git status --short`); only ignored files changed → say no commit is needed.
5. Last line: "Next: open a new session and type /start".
