# ADR 0001 — Architecture of flow

Date: 2026-11-30 · Status: superseded by ADR 0002 (2026-12-12) · Revisable defaults marked *(rev)*.

## Context
Rules for Claude Code sessions lived in one canonical file copied (gitignored) into each repo;
copies drifted (canonical v1.3, copies v1.1). In the seed research repo 6 of 15 rules lived only in
a retro or a prompt, two agents were created and never used, and the gitignored workflow state was
lost once (seed §B, §D, §G). Inventory of 7 sources: `docs/inventory.md`.

## Fixed decisions (owner, 2026-11-30)
1. Two files: `flow.md` (short rules, read every session) + `LESSONS.md` per repo (append-only, read at handoff/consolidation).
2. Rules reach repos through one pointer in the global `~/.claude/CLAUDE.md` to the flow clone; repos keep only their own rules.
3. Sessions start from a "next session" block in `STATE.md` + generic skills; a full prompt only at kickoff or phase change.
4. Core `flow.md` + one module per work type, added after 2 repos of that type.

## Alternatives
- **A — tracked everywhere.** `LESSONS.md` + `notes/` tracked in every repo; start/handoff skills in `flow/skills/` symlinked into `~/.claude/skills/`; `collect.sh` globs `~/projects/*/LESSONS.md`; version header + CHANGELOG + tag.
- **B — private store.** Notebooks outside the repos in `~/.flow-private/lessons/<repo>.md`; skills copied into each repo from `templates/`; `collect.sh` reads a registry file; versions only by commit sha.
- **C — tracked by default, local where not owned.** As A, but in repos owned by others `LESSONS.md` is excluded via `.git/info/exclude`; repo skills may wrap the global ones; `collect.sh` globs `LESSONS.md` + `notes/RETRO.md` plus optional extra paths; version header + changelog at the end of `flow.md` + tag per minor version.

## Criteria

| criterion | A | B | C |
|---|---|---|---|
| tokens read each session | flow.md + STATE | same | same |
| drift between copies | low (one source, symlink) | high (8 copied skills) | low; wrappers can break |
| cost of adding a lesson | 1 line in repo | 1 line at an external path the agent must remember | 1 line in repo |
| privacy risk | high: tracked in others' repos and public remotes | low | medium: own repos only, `collect.sh` gate before flow |
| works on another machine without the clone | lessons yes, rules no | nothing | lessons yes, rules no (pointer says how to clone) |
| fits code and writing repos | yes | weak: nothing in the repo | yes |
| loss at consolidation (seed §F) | low: git history + archive pointer | medium: unversioned folder | low; excluded notebooks backed up only by the flow archive |

## Blind review (Sonnet subagent, architectures only, no scores, no preference)
- **A:** tracked notebooks enter others' history or get pushed with names/paths; symlinked skills fail silently on a new machine. Cheapest check: `git status` in a not-owned repo after creating `LESSONS.md`; grep drafts for names/paths.
- **B:** the private folder is a single point of loss (same failure as the gitignored state); copied skills drift; registry goes stale. Cheapest check: compare skill checksums across two repos after a week.
- **C:** `.git/info/exclude` is per clone and manual, and the mode is invisible from inside the repo; wide `collect.sh` inputs can duplicate lines. Cheapest check: throwaway clone + `git check-ignore -v LESSONS.md`; run `collect.sh` twice, inbox must not grow.
- Ranking: C > A > B.

## Decision
**C**, with the critic's fixes applied:
- the kickoff of a not-owned repo adds the exclude line and the `STATE.md` header states `lessons: tracked | local`;
- `collect.sh` writes one inbox per date (overwrite, not append), drops duplicate lines, and runs with every env var unset;
- repo skills call global skills by name, never copy their text.

Defaults chosen without asking *(rev)*:
- notebooks and `notes/` tracked in own private repos (the gitignored state was lost once); in a public repo `notes/` stays ignored when it holds unpublished work and only `LESSONS.md` is tracked (found 2026-11-30 applying flow to the first repo);
- skills global under `~/.claude/skills/`, symlinked from `flow/skills/` (not written yet: next session);
- `~/projects/flow.md` becomes a 3-line pointer stub to the clone;
- cost: the `Flow:` line counts tool calls and subagents; a Stop hook that reads context tokens from the transcript (seen in a code repo) is a candidate (`modules/code.md`), to be tried in one repo before going core;
- consolidation when `seen ≥ 2`, the user confirms, or one hit cost ≥ 1 session; `collect.sh` at each phase end or monthly.

## Consequences
- Rule edits happen once, in flow; repos never hold copies of `flow.md`.
- Privacy is enforced twice: lesson wording (`docs/lessons_format.md`) and the `collect.sh` gate with a private term list kept outside the repo.
- A repo excluded from git keeps lessons only on disk until collected: collect before deleting a clone.
- Open: skills directory, tag cadence after v2.0, hook-based cost measure.
