# ADR 0003 — One tracked state file per repo, shared across machines and the dashboard

Date: 2026-12-12 · Status: accepted · Extends ADR 0002.

## Context
The user works on a laptop and on a workstation, and plans a dashboard that shows every project's
progress and returns decisions. Found on 2026-12-12:
- State lived in 5 formats and paths (`_agent/STATUS.md`, `notes/STATE.md`, `state/*.md`, …) and 3
  families of start/end skills. Workflow markdown is gitignored by the user's global rule, so the most
  mature repo moved its state between machines by archive and USB stick.
- ADR 0002's records were per machine, keyed by folder name; the workstation runs under another user,
  so its transcript folders and paths differ.
- Python on the laptop is 3.10: no `tomllib`, no YAML in the standard library.
- Of 16 own repos, 8 public and 8 private; no tracked data files in the public ones.

## Decisions (owner, 2026-12-12)
1. **`progress.json`, tracked, is the only shared state** of a managed repo: phase, weighted milestones,
   ≤ 5 next steps, the next session's handoff (goal, runnable done-when, call budget, read, skip), open
   decisions. It replaces `STATUS.md` and `NEXT_SESSION.md`; `_agent/` stays local for scratch. The global
   rule carries an explicit exception for it. JSON: read by Python's standard library and the browser.
2. **Records per host, keyed by git remote**: `records-<host>.jsonl` in `FLOW_DATA`, a clone of a private
   `flow-data` repo. Append-only files per host merge without conflicts.
3. **Decisions return as GitHub issues** labelled `decision`, never as commits from outside: the
   dashboard token needs Issues write and Contents read only, and no edit races a local session.
   The start hook lists them; Claude applies them and edits `progress.json`.
4. **Visibility follows content.** A repo whose state or code reveals patients, lab data, unpublished
   results, controlled-access data or others' work is private; otherwise it may be public. `progress.py
   check --public` flags paths, emails, patient ids, accessions, tokens and the user's private term list.
   Only the user changes visibility; repos owned by others are refused by `init.sh`.

## Alternatives rejected
- Archive + USB for state, `progress` only for the dashboard: two sources that drift.
- Metrics per machine only: the weekly review would miss one machine.
- Dashboard writes `answer` into the file: Contents write in a browser token; conflicts with local edits.
- YAML: flow's hooks could not validate it without a third-party package.

## For the dashboard (constraints it inherits)
Read `progress.json` (Contents API, read) and `flow-data/records-*.jsonl`; write only issues.
GitHub Pages sites of one account share the origin `<user>.github.io`: a token in `localStorage` is
readable by every Pages site of that account. Keep the token in memory or `sessionStorage`, or serve
the app from its own origin.

## Check on 2026-12-26
| metric | target | roll back if |
|---|---|---|
| managed repos with a valid `progress.json` | the pilots | a pilot fails `check` twice → revisit the schema |
| sessions whose start saw the remote ahead and pulled first | all | an edit conflict on `progress.json` → move `next`/`handoff` out of it |
| privacy hits in public repos at commit | 0 | any hit committed → the repo goes private or `progress.json` leaves it |
