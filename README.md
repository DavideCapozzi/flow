# flow

Working rules for Claude Code sessions, shared across my repos and improved by what each session teaches:
which model is enough for which task, which checks prevent which errors, which state files earn their place.

## Layout
| path | what |
|---|---|
| `flow.md` | core rules, read every session (≤ 80 lines) |
| `modules/<type>.md` | rules per work type: `research` (active), `code` and `writing` (stubs) |
| `docs/lessons_format.md` | format and life of a lesson |
| `templates/LESSONS.md` | notebook to copy into a repo |
| `scripts/collect.sh` | gathers repo notebooks into `inbox/<date>.md`, blocks private lines |
| `lessons/<repo>.md` | consolidated lessons, each with status and the rule it became |
| `docs/decisions/` | ADRs; `docs/inventory.md` the workflows flow started from |
| `LESSONS.md` | flow's own notebook |

## Use it from a repo
1. Clone once: `git clone <url> ~/projects/flow`.
2. One pointer in `~/.claude/CLAUDE.md`: read `~/projects/flow/flow.md` every session. No copies in repos.
3. In the repo: `STATE.md` (≤ 40 lines, "next session" block), `LESSONS.md` from `templates/`, repo-only rules in its `CLAUDE.md`. Research repo: its `CLAUDE.md` says "apply flow `modules/research.md`".
4. Repo owned by someone else: add `LESSONS.md`, `STATE.md`, `notes/` to `.git/info/exclude`. Public repo with unpublished work in `notes/`: keep `notes/` ignored, track only `LESSONS.md`.

## Add a lesson
- In a session: the `Flow:` line of a reply names evidence → change. If kept, the handoff appends one line to the repo's `LESSONS.md` (`docs/lessons_format.md`). Seen again → raise `seen`.
- In flow, from time to time (phase end or monthly):
  ```
  scripts/collect.sh            # exit 2 = private lines blocked: fix them in the repo, rerun
  ```
  Review `inbox/<date>.md`. Promote when `seen ≥ 2`, the user confirms, or one hit cost ≥ 1 session: `G` → `flow.md`, `G?` → a module, `P` → stays in the repo. Archive the line in `lessons/<repo>.md` with its status, bump the version and changelog in `flow.md`, commit, then set the repo line's status to the destination.

## Privacy
flow is public. No people's names, user names, home paths (`~` only), lab, patient or unpublished data. `collect.sh` blocks built-in patterns and the private list in `~/.config/flow/private_terms` (never committed). Test: `tests/test_collect.sh`.

## Add a module
Only after 2 repos of that type used flow: turn the stub's candidate lessons that recurred into rules.
