---
name: start
description: Start a work session in any repo - pre-flight, sync check, read the handoff in progress.json, state goal, done-when, units with context size and executor, wait for the user's OK. Installed from the flow repo.
disable-model-invocation: true
---
# start (flow; cap: this file ≤35 lines)

1. Pre-flight in ONE Bash call: `basename "$PWD"`; `ls -d ~/micromamba/envs/"$(basename "$PWD")"`
   (the project env; tools live there, not on PATH); `git status -sb | head -5`; `hostname`.
2. Act on the `[flow]` start lines first, in this order:
   - remote ahead → propose `git pull` (the other machine or the dashboard changed the repo); never
     edit before the user answers;
   - `decision` issues → these are the user's decisions: apply them to `progress.json` (set `answer`,
     then drop the decision once applied) and to the repo files the step needs.
3. Read, in order and nothing else: the prompt file the user named, else `progress.json` (`handoff`,
   `next`, open `decisions`); no `progress.json` → `_agent/NEXT_SESSION.md` and suggest
   `$FLOW_HOME/scripts/init.sh .`. Then `$FLOW_HOME/flow.md` (the rules, ~1.5k tokens) and this repo's notes from
   earlier sessions: `python3 "$FLOW_HOME/scripts/flow_hook.py" notes` (private: never copy them into tracked files).
4. A repo start skill in `.claude/skills/` (e.g. `session-start`) adds repo checks: read it by path and run it
   yourself, never ask the user to type it; its
   state files yield to `progress.json` once the repo has one.
5. Units: split the goal into ordered units, each with a context size by fixed caps: S < 60k, M < 120k;
   larger is L → split it (the plan command refuses L). Executor by fixed rule, never by taste:
   wide reads or searches whose parts are independent → `sub` (Haiku, Sonnet when it must judge; brief
   with purpose, facts, ≤ 15 calls, return format); decisions, synthesis, writing, coupled code → main.
   Main units summing over 180k → the session takes only the first units; the rest go to the handoff.
6. Report in ≤ 6 lines, in the user's language: goal, done-when (a runnable check), units
   (e.g. `S read, M:sub survey, M code`), call estimate (handoff budget, or
   `python3 "$FLOW_HOME/scripts/flow_hook.py" budget`), decision at stake. Missing done-when → propose one.
   Then at most 3 of the notes, only those that change how this goal is done, one line each; none → say nothing.
7. After the user's OK, record the units, then start the first:
   `python3 "$FLOW_HOME/scripts/flow_hook.py" plan latest --units S,M:sub,M`.
