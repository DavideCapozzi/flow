# retro (flow; read by /end only when `now` prints `retro: due`; cap: this file ≤ 25 lines)

F="$FLOW_HOME/scripts". The reasons in `retro: due (...)` say where to look. No subagents, no other sessions.

1. Candidates: at most 3, from this session only, most costly first, each as
   `moment (evidence: the prompt or call, cost in calls or rounds) → lesson → destination → file`.
   No moment, no candidate: generic advice written at the end of the work is dropped.
2. Filter: would the system catch it alone next time (a test, a check, the done-when already does)? → drop it.
3. Destination by fixed rule, the first that fits:
   - mechanical and checkable → `check`: a test, a `make check` target, a script line;
   - hard to find → `pointer`: one line in a file sessions already read (handoff `read`, README, verification doc);
   - judgement → `rule`: one line in a doc read at review (`flow.md`, `modules/<type>.md`, `templates/prompt.md`);
   - none fits yet → `note`: left for /flow-review.
   Never `CLAUDE.md`, never a new `progress.json` field, never a lessons notebook.
4. Zero candidates → no question. Otherwise ONE AskUserQuestion, multiSelect: one option per candidate
   (label = the lesson, description = moment → destination → file) plus "none".
5. Apply only the chosen ones, in the stated file; a public repo gets generic text only (no names, paths, data).
6. One note per candidate, chosen or not, generic text:
   `python3 "$F/flow_hook.py" note "lesson: applied|skipped check|pointer|rule|note: <lesson>"`.
   The report counts them under `## lessons`; /flow-review tightens the trigger when few are applied.
7. In the /end output: one line `retro: N candidates, M applied`.
