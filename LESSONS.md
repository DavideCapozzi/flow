# LESSONS — flow

Format: `docs/lessons_format.md`. This file is the first test of the format.

- 2026-11-30 · flow · s1 · class: cost · trigger: inventory of 7 workflow sources · evidence: phase 1 in 7 of 12 budgeted calls by reading 2–4 sources per call with head/sed/awk sections · change: batch independent section reads into one call · check: inventory calls ≤ number of sources · scope: G · seen: 1 · status: flow.md §2
- 2026-11-30 · flow · s1 · class: review · trigger: blind design review · evidence: 1 Sonnet subagent, 0 tool calls, ~27k tokens, 13 s; ranking matched, but it added 2 fixes adopted in ADR 0001 (exclude at kickoff, idempotent collect) · change: give the critic the fixed facts and no tools for design reviews · check: ADR lists critic fixes · scope: G · seen: 1 · status: new
- 2026-11-30 · flow · s1 · class: tooling · trigger: adding dedupe to a shell script with a pipe · evidence: `{ … } | awk` ran the block in a subshell, lost the blocked counter, exit 0 on dirty input; caught by the fixture test, 2 calls · change: every script with an exit-code contract gets a fixture test before commit · check: tests/ has a test per script · scope: G · seen: 1 · status: new
- 2026-11-30 · flow · s1 · class: privacy · trigger: naming archive files after repos · evidence: a repo name can reveal a research target; the first archive keeps its name by owner's choice · change: archive under a neutral alias when the repo name reveals the topic; real name goes in the private term list · check: collect.sh blocks the real name · scope: G · seen: 1 · status: new
