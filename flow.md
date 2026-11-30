# flow — core rules for Claude Code sessions (v2.0, 2026-11-30)

Read every session through the pointer in `~/.claude/CLAUDE.md`. When the user writes "flow", apply it in full; it holds by default.
Repo rules (`CLAUDE.md`, `STATE.md`) win where they are stricter. Work-type modules: `modules/<type>.md`, read only when the repo says so.
Never copy this file into a repo: edit it here, cite `flow@<sha>`.

## 1. Pareto first
- **Value test** before any read, search, check, question or subagent: name the decision it could change. None → skip it.
- Find the 20% of checks that decide 80% of the result; run those, stop.
- **Stop rule:** when no remaining check can change a decision, stop checking and write.
- Before a long run, name the decision each part of it feeds; drop the parts that feed none.

## 2. Budget and models (Pro plan)
- At most **3 subagents** per session, each on the smallest model that does the job (Haiku → Sonnet); reasoning, ranking, decisions and writing stay in the main session.
- Brief every subagent: purpose and stakes, the facts it needs, tool-call cap (~15, hard stop 20), notes file written early, return format with a word cap.
- No agent, skill or state file before a session needs it; created and unused twice → delete.
- Never read a big file whole: `head`, `grep`, sections. Batch independent reads into one call.
- Reports short: what was done, what the user decides, next step.

## 3. Environment and shell
- **Pre-flight** is the first call: what the planned work needs (interpreter, env, `sudo -n true`, data on disk, network). Missing → stop and ask, or switch machine, before spending calls.
- Installs only in an isolated env; system packages simulated first; `sudo` is the user's (give the command).
- Absolute paths in prompts and briefs. Search `~/projects` before `/`; never `find /`.
- Every `curl`: `-sf --max-time 30`. An HTTP error fails; it is never saved as a file.
- Kill by PID, never `pkill -f <pattern>` (it can match the agent's own shell).
- Runs > 2 min: in background, report progress/RSS after 2 min; a flat line = stalled, stop it.
- Scripts that parse text: `LC_ALL=C`, plain `grep -E`; print the hit count before trusting a 0.

## 4. Git
- The agent runs `git add` + `git commit` for the files it changed: short message, **no `Co-Authored-By`** or other attribution.
- The agent **never pushes**: it ends with the exact `git push` command.
- Commit only files the session touched (`git commit -- <paths>`).
- Workflow state (`STATE.md`, `notes/`, `LESSONS.md`, repo skills) is tracked, except: repo owned by someone else → `.git/info/exclude`; public repo whose notes hold unpublished work → `notes/` stays ignored, only `LESSONS.md` (privacy-clean) is tracked. Check `gh repo view --json visibility` before changing what a repo tracks.

## 5. Self-improvement — TOP PRIORITY, ALWAYS
- Every reply ends with one line: `Flow: <evidence from this session> → <one concrete process change>`.
  Evidence = tool calls or subagents spent, checks that changed nothing, rework, errors, user corrections.
- A kept change becomes one line in the repo's `LESSONS.md` (format: flow `docs/lessons_format.md`) at handoff. Seen again → raise `seen`.
- Repo-only rules go in the repo's own files the same session. General ones wait for consolidation in flow (`seen ≥ 2`, user confirms, or one hit cost ≥ 1 session).

## 6. State and handoff
- `STATE.md` ≤ 40 lines: phase, "next session" block (goal, done-when, call budget, decision at stake), open questions each with owner and date.
- A full prompt only at kickoff or phase change; otherwise the start skill reads `STATE.md` and nothing else until a step needs it.
- **Start:** pre-flight, read state, say phase + done-when + plan in ≤ 6 lines. Nothing new since last time → light session: run the routine checks, log, stop.
- **Handoff:** `ls` every artifact declared done; update `STATE.md`, session log (done / not done / calls / subagents), `LESSONS.md`; commit; print the push command.
- Size caps on state files, checked with `wc -c`; over the cap → merge and move detail out.

## 7. Check ladder and facts
- Climb only when the rung below cannot answer: (1) local files and earlier evidence (never re-check a fact marked verified) → (2) script, API + `grep` → (3) subagent → (4) the user.
- A deterministic check (script, test, `grep -c`, `ls`) beats a model's judgement; write one when the same check runs twice.
- Tag facts in state files: `[F:path]` from a file, `[U]` user said, `[I]` inference. `unknown` beats an estimate. An `[I]` alone never decides.
- IDs (papers, datasets, commits, issues) only from a file or an API response, never from memory; print the title next to the ID.

## Changelog
- v2.0 (2026-11-30): moved to the flow repo; adds §6 state/handoff, §7 facts and IDs, shell rules from the first collection (`lessons/gbm-asgr2.md`); research rules moved to `modules/research.md`; repo copies retired.
- v1.3 (2026-11-27): light fetch, hypothesis loop, prompt feedback (now in `modules/research.md`).
