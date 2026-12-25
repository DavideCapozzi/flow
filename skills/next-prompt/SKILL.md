---
name: next-prompt
description: Write the prompt for the next session from this session's evidence - compare the start prompt with what actually happened, ask the user only for what is missing, and write a new prompt version with the techniques the task calls for. The user gives only goals and cautions as arguments. Installed from the flow repo.
disable-model-invocation: true
argument-hint: <goals and cautions for the next session>
---
# next-prompt (flow; cap: this file ≤45 lines, chat output ≤ 15 lines)

User intent (verbatim, never dropped or diluted): $ARGUMENTS
Empty intent → propose the goal from `progress.json` `next` and the evidence, and confirm it as the first gap question.
H="$FLOW_HOME/scripts/flow_hook.py".

1. Evidence in ONE Bash call: `python3 "$H" now` (start prompt, calls vs budget, context, interrupts);
   `python3 "$H" budget`; `python3 "$FLOW_HOME/scripts/progress.py" summary progress.json`;
   `python3 "$H" report --days 30 | grep -F "$(basename "$PWD")"` (this repo's line and lessons).
   Then read the start prompt named by `now` (if any). This session's own conversation is the main evidence.
2. Retro, ≤ 6 lines in chat: what in the start prompt held, what cost calls or questions (scope drift,
   missing criteria, reads that changed nothing, questions the prompt should have settled), done-when met?
   Each line: `prompt said/omitted X → what happened (number) → keep / change`.
3. Classify the next session and pick techniques for it, not a fixed template:
   - decision: explicit criteria with priority, equivalence margins ("below X is a tie"), options with
     trade-offs, the user decides at named checkpoints (AskUserQuestion, ≥ 2 options, recommended first);
   - build: ordered steps, test first, stop rules; a runnable `Quick check:` (tests of the files touched + one real
     run, < 3 min; a change that can alter results adds the case it could break) between steps, the done-when once at the end;
   - exploration: hypotheses, cheapest probe first, which result changes which decision, stop rule;
   - review: checklist, severity, evidence per finding.
   Always: XML-tagged sections; the why next to each constraint; facts with their source; read/skip lists;
   budget from `budget` (lower only with a reason); a runnable done-when. A role is one functional line
   (who, judged by what), never a substitute for criteria. Examples only where an output format matters.
4. Gaps: list what the prompt needs that neither the intent nor the evidence gives (e.g. acceptance
   thresholds, target venue, what is fixed vs open, output of the session). Ask them in ONE AskUserQuestion
   (≤ 3 questions, recommended default first). None → no question.
5. Write `_agent/prompts/<topic>_v<N>.md` (gitignored; same topic as the start prompt → N+1, never
   overwrite; new topic → v1). In the user's language, ≤ 80 lines. Sections: header comment (version, date,
   `changes from v<N-1>: evidence → change`), `<role>`, `<goal>`, `<user_intent>` (the intent verbatim),
   `<context>`, `<constraints>`, `<steps>`, `<done_when>`. Public repo: no data, names or results in it.
6. Point the handoff at it: `progress.json` `handoff.goal` (one line) and `handoff.read` first item = the
   prompt path; run `progress.py check progress.json` (`--public` if public). `/end` keeps this handoff.
   No `progress.json` → offer `bash "$FLOW_HOME/scripts/init.sh" .` in the gap question; declined → path only.
7. Log: `python3 "$H" note "prompt: <topic> v<N>: <main change>"`. Report: path, the 3 main changes,
   the gap answers used, and the start line for the new session: `esegui <path>`. Then suggest `/end`.
