---
name: start
description: Start a work session in any repo - pre-flight, read only the next-session prompt and status, state goal, done-when and call budget, wait for the user's OK. Installed from the flow repo.
disable-model-invocation: true
---
# start (flow; cap: this file ≤30 lines)

If this repo has its own start skill in `.claude/skills/` (e.g. `session-start`), run that instead and stop here.

1. Pre-flight in ONE Bash call: `basename "$PWD"`; `ls -d ~/micromamba/envs/"$(basename "$PWD")"`
   (the project env; tools live there, not on PATH); `git status --short | head -20`; `hostname`.
2. Read only, if present: the prompt file the user named, else `_agent/NEXT_SESSION.md`; then the first
   40 lines of `_agent/STATUS.md`; then `$FLOW_HOME/flow.md` (the rules, ~1.5k tokens). Do not read
   code, data or docs yet.
3. If the `[flow]` start line asks for the previous session's done-when verdict, ask it first
   (one AskUserQuestion, options yes / partial / no) and record it with the command it gives.
4. Report in ≤ 6 lines, in the user's language: goal, done-when (a check that can be run: test, `ls`,
   `grep -c`), call budget, plan in ≤ 3 steps, the decision at stake. No done-when or budget in the
   prompt → propose them.
5. Wait for the user's OK before the first step.
