---
name: start
description: Start a work session in any repo - pre-flight, sync check, read the handoff in progress.json, state goal, done-when and call budget, wait for the user's OK. Installed from the flow repo.
disable-model-invocation: true
---
# start (flow; cap: this file ≤35 lines)

1. Pre-flight in ONE Bash call: `basename "$PWD"`; `ls -d ~/micromamba/envs/"$(basename "$PWD")"`
   (the project env; tools live there, not on PATH); `git status -sb | head -5`; `hostname`.
2. Act on the `[flow]` start lines first, in this order:
   - remote ahead → propose `git pull` (the other machine or the dashboard changed the repo); never
     edit before the user answers;
   - previous verdict missing → one AskUserQuestion (yes / partial / no), record it with the given command;
   - `decision` issues → these are the user's decisions: apply them to `progress.json` (set `answer`,
     then drop the decision once applied) and to the repo files the step needs.
3. Read, in order and nothing else: the prompt file the user named, else `progress.json` (`handoff`,
   `next`, open `decisions`); no `progress.json` → `_agent/NEXT_SESSION.md` and suggest
   `$FLOW_HOME/scripts/init.sh .`. Then `$FLOW_HOME/flow.md` (the rules, ~1.5k tokens).
4. A repo start skill in `.claude/skills/` (e.g. `session-start`) adds repo checks: run it too, but its
   state files yield to `progress.json` once the repo has one.
5. Report in ≤ 6 lines, in the user's language: goal, done-when (a runnable check), call budget, plan
   in ≤ 3 steps, decision at stake. Missing done-when or budget → propose them.
6. Wait for the user's OK before the first step.
