# Inventory of existing workflows (2026-11-30)

Sources read once to bootstrap flow. Repo names are generic labels except the seed repo.
Scope: `G` general, `P` that repo only, `G?` general under the stated condition.

## Sources

| id | source | artifacts (state · skills · agents · scripts · rules) | generalizes | missing vs seed |
|---|---|---|---|---|
| S0 | seed: research repo `gbm-asgr2` (5 sessions) | STATE ≤ 40 lines, SESSIONS, RETRO, PROMPT_LOG, LEDGER, EVIDENCE ids · start/handoff/loop skills · blind skeptic (Sonnet), 2 unused retrieval agents · streamed full-text grep script · 15 rules (seed §D) | start/handoff + `ls` check G; loop, light fetch G? (research) | reference; 6/15 rules live only in RETRO or a prompt; state gitignored, lost once |
| S1 | `~/projects/flow.md` v1.3 | rules §1 Pareto, §2 budget, §2b env, §3 git, §4 `Flow:` line, §5 placeholder, §6 light fetch, §7 hypothesis loop | §1–4, §2b G; §6–7 G? (research) | no state/handoff rule, no notebook, no `ls` check, no ID rule; repo copies still v1.1 (drift, already visible) |
| S2 | research repo B (single `FLOW.md`) | STATUS, cards with front matter, EVIDENCE, DOMANDE, MACHINES · step table "run it when" · role table + 8-part subagent brief · route table with dates + blocked list · script that regenerates the board from one source of truth | brief template G; route/blocked table G; "light session" G; generated views G? (when ranking) | no notebook format; RETRO free text; no git writes |
| S3 | code repo owned by another person (patterns only) | start / handoff / check skills; start and handoff `disable-model-invocation`; check = results-identical run vs baseline of main; handoff proposes git commands | check-vs-baseline G? (refactor); manual-only skills G | no notebook (not read) |
| S4 | code repo C (app design) | start/handoff skills · 3 Sonnet agents with tool allowlists (skeptic, evidence, scout) · Stop hook printing context tokens used + handoff done, read from the transcript | measured context cost G (closes seed §G "costs never measured") | no lesson notebook; agents all Sonnet |
| S5 | learning repo (workflow written as a doc) | per-folder CLAUDE.md · `journal/progress.md` handoff · deterministic scripts (env check, headless notebook run, notebook reader) · upstream gitignored + manifest committed · "who writes what" table + hint ladder | manifest-not-data G; per-folder CLAUDE.md G? | no retro, no cost record, no state-vs-disk check |
| S6 | writing repo (multi-session prompt) | `state/` files with char caps checked by `wc -c` · read-at-start column · fact tags `[V:path]`/`[U]`/`[I]` · LESSONS.md read every start, `## From user` overrides, ≤ 15 active · feedback checklist · PROMPT_CHANGELOG decided by user · deadline rule | caps + tags G; checklist G | lessons have no scope/seen/link, never leave the repo; no git |

## Candidate lessons

| id | module | lesson | scope | source |
|---|---|---|---|---|
| C1 | core | value test before any read/check; stop rule | G | S1 §1, S2 |
| C2 | core | check ladder: local file → API + grep → subagent | G | S1 §2, S2 |
| C3 | core | ≤ 3 subagents, smallest model, written brief (purpose, budget, return format), notes file early | G | S1 §2, S2 |
| C4 | core | pre-flight as first call; user clears blockers before launch | G | S0 D, S1 §2b |
| C5 | core | absolute paths in prompts; never `find /`, search `~/projects` first | G | S0 D |
| C6 | core | kill by PID, never `pkill -f` | G | S0 D |
| C7 | core | every `curl` gets `-sf --max-time 30` | G | S0 D, S1 §6 |
| C8 | core | STATE ≤ 40 lines with a "next session" block; prompt only at kickoff/phase change | G | S0 B/E, decision 3 |
| C9 | core | handoff runs `ls` on every artifact declared done | G | S0 D |
| C10 | core | workflow state (notes, LESSONS, skills) is versioned, not gitignored | G | S0 G |
| C11 | core | size caps on state files, checked with `wc` | G | S6 |
| C12 | core | tag facts `[F:path]`/`[U]`/`[I]`; `unknown` instead of an estimate | G | S0, S6 |
| C13 | core | IDs only from repo/API output, title printed next to the ID | G | S0 D |
| C14 | core | cost measured (context tokens via hook), not estimated | G? (hook installed) | S4, S0 G |
| C15 | core | no agent or file before a session needs it | G | S0 B/G |
| C16 | core | start/handoff skills manual-only (`disable-model-invocation`) | G | S3, S4 |
| C17 | core | long run: name the decision first, check progress/RSS after 2 min | G? (runs > 2 min) | S0 D |
| C18 | core | grep in scripts: `LC_ALL=C`, check hit count before trusting 0 | G? (scripts parsing text) | S0 D |
| C19 | core | open questions carry an owner and a date | G | S0 G |
| C20 | core | light session when nothing new arrived | G | S2 |
| R1 | research | hypothesis loop with one-line step contract | G? | S0, S1 §7 |
| R2 | research | gate numbers fixed before data | G? | S0 D |
| R3 | research | light-fetch ladder + weight × disk budget | G? | S0, S1 §6 |
| R4 | research | evidence ids, never re-checked; negative result in a standard form | G? | S0, S2 |
| R5 | research | dated route table + blocked list per machine | G? | S0, S2 |
| R6 | research | slow literature queries in background, capped list | G? | S0 D (prompt only) |
| R7 | research | blind critic before pivot/stop, then ADR | G? | S0, S2, S4 |
| K1 | code | results-identical check vs baseline of main for refactors | G? | S3 |
| K2 | code | critic reviews diffs, not storylines | G? | S0 G |
| K3 | code | deterministic scripts for env check and runs | G? | S5 |
| K4 | code | upstream/data gitignored, manifest committed | G? | S5 |
| K5 | code | tool allowlist per agent | G? | S4 |
| W1 | writing | overwrite and consolidate; only the session log is append-only | G? | S6 |
| W2 | writing | citation check: ID + title | G? | S0 G, S6 |
| W3 | writing | gate = reviewer criteria / rubric | G? | S0 G, S6 |
| W4 | writing | deadline rule: near the deadline, ship with gaps marked | G? | S6 |
| W5 | writing | a user-override section in the notebook | G? | S6 |
