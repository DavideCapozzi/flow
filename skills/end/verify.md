# verify (flow; read only when `now` prints `verify: due`; cap: this file ≤ 45 lines)

One independent verifier for every project; `docs/verify.md` says how to run this one (ADR 0008).

1. Write to a scratch folder: `change.diff` (the due files, committed or not, since the session started) and
   `requirements.md` (what was asked: the user's words, the handoff goal, the decision taken). Leave out what you concluded,
   tested or doubt, also in the diff (no changelog, no "Checks" section, no `progress.json`). Changed several times → the last state.
2. Launch ONE subagent, Sonnet, with the brief below and the paths filled in. It counts in the 3 per session.
3. Rerun the command of every finding yourself. Keep it only when the output shows the error and breaks a requirement or a
   shown result. Spot-check one line of "Checked and correct" that matters: "correct" covers only the inputs it names.
4. Record: `python3 "$FLOW_HOME/scripts/flow_hook.py" verified latest --found N --kept N`.
5. Kept findings: an error of this session, small → fix it with a test that fails first, rerun the done-when. One that changes
   reported numbers or a method, or older than this session → show it to the user, do not fix it unasked.
   Report one line per finding; none → "verifier: nothing found", never "results correct".

## Brief
> You are an independent verifier. Someone changed code that produces results. Find where the results are wrong and prove each
> finding with a run. You did not write the change; nobody will tell you what its author concluded.
> Read first: <requirements.md>, <docs/verify.md>, <change.diff>; then only the code you need in <repo>. Write only in <scratch/work>.
> Scope: the results the changed code produces or passes through, and what tables and texts say about them. An error in older code
> the change relies on counts, if it makes a shown result wrong.
> 1. From the requirements list the results that must hold. Do not start from the existing tests: they passed for the author.
> 2. Try to break them on small invented data, against an independent calculation, never the code's own output. Always include,
>    where they apply: a value exactly equal to a threshold, also when the threshold is computed; ties; an empty, constant or
>    single-case group; missing values; a model that does not converge.
> 3. Report only what a run shows. No style, naming, missing tests or future risks. "No findings" is a valid result.
> Limits: about 15 tool calls, hard stop 20. Do not edit the repo, no git commands, no git history, no notes, `progress.json` or
> other copies of the project, no web.
> Return ≤ 500 words. Per finding, most serious first: title; exact command; output printed; output required; what it breaks.
> Then "Checked and correct:" with the inputs tried for each result, and "Not checked:".
