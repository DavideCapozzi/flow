# retro (flow; read by /end only when `now` prints `retro: due`; cap: this file ≤ 30 lines)

F="$FLOW_HOME/scripts". The reasons in `retro: due (...)` say where to look. No subagents, no other sessions.

1. Candidates: at most 3, from this session only, most costly first, each as
   `moment (evidence: the prompt or call) → lesson → destination → file`. No moment, no candidate.
   Would the system catch it alone next time (a test, a check, the done-when)? → drop it.
2. Destination by fixed rule, the first that fits:
   - mechanical and checkable → `check`: a test, a `make check` target, a script line;
   - hard to find → `pointer`: one line in a file sessions already read (handoff `read`, README, verification doc);
   - judgement → `rule`: one line in a doc read at review (`flow.md`, `modules/<type>.md`, `templates/prompt.md`).
   Never `CLAUDE.md`, never a new `progress.json` field, never a lessons notebook.
3. Filter by script, never by taste: scope `flow` = a file in `$FLOW_HOME`, `repo` = this repo only. Count the calls lost, then
   `python3 "$F/flow_hook.py" candidate --scope flow|repo --match "<regex of the problem>" --cost N --lines N`.
   Read the matches it prints: different problems → narrower regex, run again. `drop` → not proposed, one note
   `friction: <problem in the words a later session would use>`, so that a second time counts.
4. At most ONE `flow` candidate per session (the `(FLOW)` one, else the most costly); the others → a `friction:` note.
5. Nothing left → no question. Otherwise ONE AskUserQuestion, multiSelect: one option per candidate plus "none".
   Label = the lesson, ending in `(FLOW)` only when the script printed it; description = seen, cost, destination → file.
   `(FLOW)` says strong evidence and a small change, not a proven gain: never word it as proven.
6. Apply only the chosen ones, in the stated file; a public repo gets generic text only (no names, paths, data).
   One note per proposed candidate: `note "lesson: applied|skipped check|pointer|rule: <lesson>"`.
7. A `flow` change applied that alters what sessions do: raise the last number of the version in the title of `flow.md`
   (3.7 → 3.7.1), one changelog line, then `python3 "$F/flow_hook.py" change add "<change>" --metric
   done|committed|reworked|ctx|tools|within|rules|repeat [--used-if "<regex on the start prompt>"]`.
8. In the /end output: `retro: N candidates, M proposed, K applied`.
