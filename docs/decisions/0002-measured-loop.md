# ADR 0002 — A measured session loop driven by hooks

Date: 2026-12-12 · Status: accepted · Supersedes ADR 0001.

## Problems measured
Source: `scripts/measure.py` on the transcripts of the 30 days before 2026-12-12 (116 sessions with
replies, 12 folders). Numbers only; per-session rows stayed in a scratch folder.

| problem | evidence | cost |
|---|---|---|
| The loop never closes | 15% of sessions end with a closing skill (17/116); 80% in the one repo with its own start/end skills, 5% (5/101) elsewhere; 9 of the 54 sessions ending above 200k were closed | the next session restarts from a hand-written prompt; no outcome is recorded |
| Collection never ran | 16 lessons `new` in 2 repos, 0 consolidated since 2026-11-30; `collect.sh` never run | lesson writing at every handoff with no return |
| Context saturates | context at the last reply: median 187k, 47% of sessions > 200k, 24% > 250k, 9% > 300k; auto-compaction in 4%; median 62 tool calls and 98 min per session | sessions are abandoned full, not closed; cache reads grow with every turn |
| No evaluation | 28% of sessions start from a versioned prompt file, 35% from another handoff `.md`; nothing links a prompt version to its done-when, calls or corrections | prompts evolve by memory |
| Conflicts with the global rules | flow v2.1 §4 tracked workflow state, the global rules require it local and gitignored; the `Flow:` reply line and the global pointer no longer existed; no micromamba pre-flight | rules nobody reads |
| Never used | `modules/code`, `modules/writing` stubs, `docs/inventory.md`, `seed/`, `STATE.md` format | maintenance only |

## Alternatives
| | automatic capture | evaluation | feedback into the next session | tokens / session | user min / week | privacy | disproved within 2 weeks if |
|---|---|---|---|---|---|---|---|
| **A. Global hooks + /start /end /flow-review** | next SessionStart measures every unmeasured session; prompt hook warns above the limit | done-when verdict (yes/partial/no) from `/end` or asked at the next start; calls vs budget; context | `/end` writes the next prompt from a template; weekly report flags prompts and repos | ~300 hook + ~1.5k `/start` + ~2k `/end` | ~10 | low: data outside repos | closed-or-judged < 50% or median end context not below 187k |
| B. Metrics only | same start hook | proxies only (calls, context, interrupts) | manual weekly review | ~0 | ~15 | low | the review yields no accepted change |
| C. Repair the lesson pipeline | none (pointer restored) | qualitative lessons | collect + consolidate | ~1.6k (`flow.md` + `Flow:` line) | ~30 | medium: text in a public repo | consolidated lessons stay 0 |

Criteria, in order: capture that needs no memory from the user; an outcome metric with a threshold;
tokens added per session; user minutes; privacy.

## Decision (owner, 2026-12-12)
A, with: context limit **250k** (`FLOW_CTX_LIMIT`); skills **global**, symlinked from `skills/` by
`scripts/install.sh` (a repo's own start/end skill takes precedence); data in **`~/.local/share/flow/`**.
Capture at the *next* start, not at session end, because sessions are abandoned rather than closed.
Removed: `Flow:` line, `LESSONS.md` notebooks, `docs/lessons_format.md`, `templates/LESSONS.md`,
`scripts/collect.sh` and its tests, `lessons/`, `docs/inventory.md`, the code/writing module stubs.
Existing notebooks in other repos stay where they are; nothing reads them any more.

## Thresholds used by /flow-review
done-when yes-rate ≥ 70% (≥ 2 verdicts); median context at end < 250k; calls ≤ budget in ≥ half the
budgeted sessions; sessions closed or judged ≥ 70%.

## Check on 2026-12-26 (`flow_hook.py report --days 14`)
| metric | baseline | target | roll back if |
|---|---|---|---|
| sessions closed or judged | 15% | ≥ 70% | < 50% → drop to B (keep the hook, remove `/end` and the question) |
| median context at end | 187k | ≤ 170k | not below 187k → revisit the limit or the warning text |
| sessions ending > 250k | 24% | ≤ 10% | unchanged → the warning is ignored; make it block new steps |
| SessionStart hook time | — | < 3 s | ≥ 3 s or any hook error in a session → uninstall (`install.sh --uninstall`) |
