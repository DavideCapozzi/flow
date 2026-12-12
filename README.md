# flow

A measured loop for working with Claude Code across many repos and two machines. Every session is
measured automatically, each repo keeps one tracked state file, and a weekly review turns the numbers
into better prompts, skills and rules. Design: `docs/decisions/` (ADR 0002 loop, ADR 0003 shared state).

## What it installs
- **Hooks** (global, `~/.claude/settings.json`):
  - *SessionStart*: measures earlier sessions into `$FLOW_DATA/records-<host>.jsonl` (tool calls, context,
    compactions, interrupts, calls vs budget; repo = git remote), shows the last session here and the
    repo's `progress.json` summary, fetches the remote and lists dashboard `decision` issues.
  - *UserPromptSubmit*: silent until 250k tokens of context; then: finish the step, `/end`, new session.
- **Skills** (symlinked into `~/.claude/skills/`): `/start`, `/end`, `/flow-review`.
- **Files**: `flow.md` (rules, read by `/start`), `templates/progress.json`, `templates/prompt.md`.

## A repo under flow
`progress.json` at the root, tracked: phase, weighted milestones, next steps, the handoff for the next
session (goal, runnable done-when, call budget), open decisions. `_agent/` holds local scratch.
`scripts/init.sh <repo>` creates both; `scripts/progress.py check [--public]` validates schema and privacy.
Public repos may hold only generic text; a repo whose state is sensitive is made private.

## One session
1. Open Claude Code. `[flow]` lines show the last session (any machine), the progress summary, commits
   to pull and decisions taken in the dashboard. A missing verdict is asked once: yes / partial / no.
2. `/start`: pull if needed, apply decisions, read the handoff, state goal, done-when, budget; your OK.
3. Work. Above 250k of context Claude finishes the step and stops.
4. `/end`: measure, verdict, update and check `progress.json`, propose one commit message. You commit
   and push (push before moving to the other machine).
5. Weekly in this repo: `/flow-review` (report, ≤ 3 changes after your OK).

Time: ~1 min per session, ~10 min per week. Forgot `/end`? The numbers are recorded at the next start.

## Install on a machine
```bash
gh repo clone <owner>/flow ~/projects/flow
gh repo clone <owner>/flow-data ~/projects/flow-data      # private; create once: gh repo create flow-data --private
~/projects/flow/scripts/install.sh --dry-run              # shows the settings.json diff
~/projects/flow/scripts/install.sh --data ~/projects/flow-data
```
`python3` (standard library) and `gh` (logged in) are enough. `install.sh --uninstall` removes links,
hooks and env; records are kept. Settings backup: `settings.json.bak-flow`. Sync records with git in
`flow-data` (pull at the start of the day, push at the end).

## Commands
```bash
python3 scripts/flow_hook.py report --days 14    # per repo and per prompt, REVIEW flags, hosts
python3 scripts/progress.py summary <repo>/progress.json
python3 scripts/measure.py --days 30             # one-off aggregate table
python3 -m unittest discover -s tests            # all tests
```

## Privacy
This repo is public: generic rules and aggregate numbers only. Session records live in the private
`flow-data`. Private regexes for the check: `~/.config/flow/private_terms` (never committed).
