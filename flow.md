# flow — rules for Claude Code sessions (v3.9.2, 2026-12-30)

Read by `/start` once per session (installed from this repo, `$FLOW_HOME`). The user's global
`~/.claude/CLAUDE.md` and the repo's `CLAUDE.md` win where they are stricter. Work-type modules:
`modules/<type>.md`, read only when the repo says so. Design: ADR 0002 (measured loop), ADR 0003 (shared state), ADR 0004 (outcome, sizing, delegation), ADR 0005 (retro), ADR 0006 (filter, assessment of changes), ADR 0007 (notes that return, guard), ADR 0008 (verifier).

## 1. The session loop
- **Measured for free.** A global SessionStart hook measures every earlier session (tool calls, context
  at end, compactions, interrupts, files edited, subagents and their tokens) into
  `$FLOW_DATA/records-<host>.jsonl`, keyed by the repo's git remote. `FLOW_DATA` is a clone of the private
  `flow-data` repo, so laptop and workstation merge.
- **Versions.** The start hook logs when the version in this file's title changes; the report groups sessions by the version
  live at their start. A change to what sessions do (rules, skills, prompt template, warnings) raises it; one to measuring alone does not.
- **Outcome from git, not from questions.** At the next start in the same repo the hook settles each
  session's `committed` (a commit before the next session starts, or one touching its edited files within 48 h)
  and `reworked` (the next session changes the same files and asks for a correction). Undecidable → null, never yes. Only repos with
  `progress.json` (adopted) are judged; the others are reported as context.
- **One shared state per repo: `progress.json`** (tracked; schema `scripts/progress.py`, template
  `templates/progress.json`): phase, milestones, next steps, the next session's handoff, open decisions.
  It replaces `STATUS.md` and `NEXT_SESSION.md`; `_agent/` stays local for scratch. New repo: `scripts/init.sh <dir>`.
- **Sync.** In a repo with `progress.json` the start hook fetches: remote ahead → pull before editing;
  `decision` issues (answers from the dashboard) → apply them first. Push before switching machine.
- **Start** (`/start`): pre-flight, read only the prompt or the `progress.json` handoff, state goal,
  done-when, units, call estimate in ≤ 6 lines; wait for the OK; record the units (`flow_hook.py plan`).
  Work split over several sessions: the done-when covers the units taken now; the release condition stays in the handoff.
- **Units, sized by context.** S < 60k, M < 120k, on top of ~45k already used at the start; L is split before starting (the plan command refuses it). When the goal changes mid-session, re-run `plan` with new units (code apart from tests/docs) and restate the budget before coding.
  Executor by fixed rule: wide, independent reads or searches → a subagent (Haiku; Sonnet when it must
  judge); decisions, synthesis, writing and coupled code → the main session. Main units over 180k in
  total → take the first ones, hand off the rest. Caps and rule change only through `/flow-review`.
- **Every prompt** names a runnable done-when (`templates/prompt.md`) and, for a build, a quick check: the quick one runs
  between changes, the done-when once after the last change. The call budget from
  `flow_hook.py budget` is an estimate for planning, not a threshold.
- **Context.** At `FLOW_CTX_SOFT` (150k) the hook says: close the current step, start no new unit,
  prepare `/end`. At `FLOW_CTX_LIMIT` (250k): finish the step, `/end`, new session.
- **Notes return.** `/start` reads this repo's notes of earlier sessions (`flow_hook.py notes`) and reports at most 3 that change how the
  goal is done. A note at `/end` that prints `seen before:` is a problem met twice: propose a check that fails on it, not another rule.
- **Guard.** A PreToolUse hook (`scripts/guard.py`) stops the forbidden shell commands and names the alternative; a rule it covers is not repeated here.
- **Verifier.** When a session changes files that can change results (`Paths:` in the repo's `docs/verify.md`), `now` prints
  `verify: due`: one independent subagent gets the change and the requirements, never your conclusion, and only findings confirmed
  by a rerun count (`skills/end/verify.md`). Run it earlier, before a long run on real data, when one follows.
- **End** (`/end`): measure; the done-when is the stop rule: with a runnable check record its result
  (never ask), without one record nothing; record the units done; one generic lesson as a note; update
  `progress.json` and run its check (`--public` in a public repo); give one pasteable git command (add, commit, push; the commit on its own line between blank lines).
  **Retro** only when `now` prints `retro: due` (interrupts, correction requests, verdict no, units not done):
  ≤ 3 lessons from moments of the session, each with a destination (check > pointer > rule), filtered by a script on how often
  the problem was seen and what it cost; at most one changes flow. `(FLOW)` = strong evidence and a small change, not a proven
  gain. One multiSelect question, apply the chosen; the dropped ones leave a `friction:` note. Smooth sessions: no question.
- **Next prompt** (`/next-prompt <goals and cautions>`): for a session that changes direction or takes
  decisions. The user gives only intent; the skill compares the start prompt with what happened, asks only
  for missing criteria, writes `_agent/prompts/<topic>_v<N>.md` and points the handoff at it. The report
  groups sessions by prompt name, so v<N+1> is measured against v<N>.
- **Review** (`/flow-review`, in this repo, when the start hook prints "review ready": ≥ 7 days and
  ≥ 15 new adopted sessions since the last `review:` note): the report flags adopted repos and prompts
  under threshold; at most 3 changes, applied after the user's OK, each logged as a `review:` note and recorded with the number
  it should move (`change add`). From 15 sessions on, each is judged alone and with its version: keep, revert or merge.
  Every review also merges or removes at least one overlapping rule.

## 2. Pareto first
- **Value test** before any read, search, check, question or subagent: name the decision it could change. None → skip it.
- Run the 20% of checks that decide 80% of the result, then stop: when no remaining check can change a decision, write.
- Before a long run, name the decision each part feeds; drop the parts that feed none.

## 3. Budget and models
- Subagents only for units the executor rule gives them (§1), at most **3** per session (above it the prompt hook warns), each on the smallest model that does the job; their count, tokens and model are measured and the review compares outcomes with and without them.
- Brief every subagent: purpose, the facts it needs, tool-call cap (~15, hard stop 20), return format with a word cap; when several run at once, a scratch subfolder of its own for each. A design critic gets the fixed facts and no tools.
- Never read a big file whole: `head`, `grep`, sections. Batch independent reads into one call.
- No agent, skill or state file before a session needs it; created and unused twice → delete.
- Reports short: what was done, what the user decides, next step. The user's own actions stand apart from what is done, each with its repo, or "nothing to do".

## 4. Environment and shell
- **Pre-flight** is the first call: the project's micromamba env (`~/micromamba/envs/<repo-dir>/bin/`; tools are not on PATH), data on disk, network, `sudo -n true` if needed. Missing → stop and ask.
- Installs only in the project env; `sudo` is the user's (give the command).
- Every install is dry-run first (`--dry-run`); one that would upgrade or replace pinned packages (e.g. a newer R) is refused: implement or pick another package.
- Absolute paths in prompts and briefs. Search `~/projects` first.
- Every `curl`: `-sf --max-time 30`; an HTTP error fails, it is never saved as a file.
- No command waits for input: check that a tool exists before using it (`command -v`), quote file variables, `</dev/null` on long commands.
- Runs > 2 min: in background, report progress after 2 min; a flat line = stalled, stop it.
- Scripts that parse text: `LC_ALL=C`, plain `grep -E`; print the hit count before trusting a 0.
- Commands handed to the user run as pasted: no placeholder to replace (read the value into a variable), one secret per block, and a last line that shows whether it worked.
- Every script with an output or exit-code contract gets a fixture test before it is used.

## 5. Git and files
- **The user commits and pushes.** Never run `git add`, `commit`, `amend`, `reset` or `push` unless asked in that moment. `/end` gives one command for the user to paste (add with explicit paths, commit, push); outside it, a commit message only when the user asks: **one** line `type(scope): description` for all uncommitted changes; never at the end of an ordinary reply.
- Workflow and handoff markdown (`_agent/`, notes about the session, a repo's `CLAUDE.md`) is local: gitignored when created, never committed. Tracked: `progress.json` (the shared state) and project docs (README, ADR, formats, tests).
- A file sent out for approval is already the final one: order the steps done by others (reference manager, layout) before sending, and never plan a rebuild that would undo them.
- Visibility follows content: a repo whose state or code reveals patients, lab data, unpublished results, controlled-access data or other people's work is private; otherwise it may be public. Only the user changes visibility; repos owned by others are never managed.
- Session records stay in `FLOW_DATA` (private). A public repo gets only generic text and aggregate numbers: no names, no `/home/<user>` paths (write `~`), no patient, lab or unpublished data.

## 6. Check ladder and facts
- Climb only when the rung below cannot answer: (1) local files and earlier evidence → (2) script, API + `grep` → (3) subagent → (4) the user.
- A deterministic check (script, test, `grep -c`, `ls`) beats a model's judgement; write one when the same check runs twice.
- Tag facts in state files: `[F:path]` from a file, `[U]` user said, `[I]` inference. `unknown` beats an estimate.
- IDs (papers, datasets, commits, issues) only from a file or an API response, never from memory; print the title next to the ID.
- What a paper found: re-read the source (full text or abstract) before repeating a claim from notes or memory to the user or in outgoing text.

## Changelog
- v3.9.2 (2026-12-30): the git command of `/end` has the commit on its own line, a blank line above and below; same result.
- v3.9.1 (2026-12-30): closing reports list the user's actions apart from what is done (retro).
- v3.9 (2026-12-30): independent verifier when files that can change results changed, due by script, run at `/end`;
  one brief for all, `docs/verify.md` per project (ADR 0008).
- v3.8 (2026-12-30): `/start` reads the repo's notes; `/end` spots a problem already noted and proposes a check; a hook stops
  `find /` and `pkill -f`, whose two rules are removed (ADR 0007).
- v3.7 (2026-12-25): retro candidates filtered by a script, `(FLOW)` mark, at most one change to flow per session; changes
  recorded with a metric and judged at the review, which also merges or removes a rule (ADR 0006).
- 2026-12-25: flow versions logged at start, `### by flow version` in the report (measuring only, still v3.6).
- v3.6 (2026-12-25, review): the report settles outcomes in every adopted repo on the machine and counts those of an older
  rule as unknown; unit caps count the ~45k of the start, S 60k, main units up to 180k; `Quick check:` in the prompt.
- 2026-12-25: with work split over several sessions, the done-when at start covers only the units taken (retro).
- v3.5 (2026-12-25): a session's files come from git too (most sessions write through Bash), so `committed` and `reworked`
  are known for most sessions; the prompt read through the `/start` handoff is recorded; warning above 3 subagents.
- 2026-12-24: `/end` gives one git command (add with explicit paths, commit, push) instead of the bare message, still
  run by the user; repo start/end skills are run by `/start` and `/end`, never typed.
- v3.4 (2026-12-18): retro at `/end` on sessions with friction, triggered by a script (`retro_due`), not by
  judgement; lessons go to checks or pointers, never to `CLAUDE.md` or a notebook; `## lessons` in the report (ADR 0005).
- v3.3 (2026-12-18): outcome from git (`committed`, `reworked`) replaces the verdict question; report split
  adopted/other, flags only on adopted; budget only an estimate; units sized by context with a fixed
  executor rule, recorded by `plan`; subagents measured; context warning at 150k; review triggered by data.
- v3.2 (2026-12-18): commit message only in `/end` or on request; no verdict question at start, `/end` judges by the
  done-when check and asks only when it cannot decide; budgets from measured sessions; restate budget when scope grows;
  `/next-prompt` writes the next session's prompt from evidence and the user's intent.
- v3.1 (2026-12-12): tracked `progress.json` as the one shared state; per-host records keyed by git remote; sync and decision issues at start; visibility follows content (ADR 0003).
- v3.0 (2026-12-12): measured loop (ADR 0002): hooks + `/start` `/end` `/flow-review`; `Flow:` line, lesson notebooks and `collect.sh` removed; workflow state local (global rule); micromamba pre-flight.
- v2.1 (2026-12-12): the user commits; the agent only proposes one commit message.
- v2.0 (2026-11-30): moved to the flow repo; state/handoff, facts and IDs, shell rules.
