# ADR 0008 — An independent verifier when numbers, methods or results change

Date: 2026-12-30 · Status: accepted · Extends ADR 0004 (delegation) and ADR 0005 (retro at `/end`).

## Context
- Errors that change a number or a method recur: about 15-20 fix commits by title in the local analysis repos, and a similar
  number of session notes. The authors' own tests had passed.
- One verifier or one per project? Both parts are needed: the method is the same everywhere, how to run a project is not.

## Decisions
1. **One verifier, in flow** (`skills/end/verify.md`): a Sonnet subagent gets the change and the requirements, never the author's
   conclusion, and reports only what a run shows. The session reruns each finding before keeping it.
2. **A few lines per project** (`docs/verify.md`, template in `templates/`): paths that can change results, how to run, where the
   numbers are, tolerance, data not to touch. Tracked, written when a repo first needs it.
3. **Due by script** (`scripts/verifier.py`): the session changed a file matching `Paths:` and no run was recorded since. `now`
   prints it at `/end`. Without the project file, a repo that holds results is told once at `/end`; tools are not.
4. **Recorded** (`flow_hook.py verified`): findings reported and confirmed, in the report.

## Trial, before building (one case)
A past change with 832 passing tests, exported without history and without the author's checks; two errors known from later fixes.
- Found: a table showed an adjusted estimate from a model that had not converged (known), and a log-rank p with the wrong degrees
  of freedom when a category has nobody at risk at any event (new, still in the current code). A third finding is a choice the
  requirements leave open. All three were confirmed by rerunning them.
- **Missed**: a computed cutoff equal to an observed value, moved by a rounding. It even listed those cutoffs as correct.
- Cost: 13 tool calls, 99 seconds, one subagent.

## Limits
- One case, one repo, one model. The brief now asks for values equal to a computed threshold: added after the miss, not tested again.
- "Nothing found" is not proof that results are correct.
- Changes to data files outside git, and results changed by a package update, do not trigger it.

Sources: pstack in cursor/plugins (`/interrogate`: only findings proven by a run; `/create-verification-skill`: one skill per
project). The automatic trigger is flow's own.
