# flow

A measured loop for working with Claude Code across many repos. Every session is measured
automatically; the user judges each session's goal with one click; a weekly review turns the
numbers into better prompts, skills and rules. Design: `docs/decisions/0002-measured-loop.md`.

## What it installs
- **Hooks** (global, `~/.claude/settings.json`):
  - *SessionStart*: measures every earlier session not yet measured (tool calls, context at end,
    compactions, interrupts, calls vs budget) into `~/.local/share/flow/records.jsonl`, then prints
    one line about the last session in this repo and, if a `_agent/NEXT_SESSION.md` exists, offers it.
  - *UserPromptSubmit*: silent until the context passes 250k tokens; then one line on each prompt:
    finish the step, run `/end`, open a new session.
- **Skills** (symlinked into `~/.claude/skills/`): `/start`, `/end`, `/flow-review`.
- **Rules**: `flow.md` (read by `/start`), `modules/research.md`, `templates/prompt.md`.

## One session, from start to evaluation
1. Open Claude Code in a repo. The `[flow]` line shows the last session's numbers. If its outcome
   was never recorded, Claude asks once: done-when met? yes / partial / no.
2. Type `/start` (or `esegui <prompt file>`). Claude states goal, done-when, call budget and plan,
   and waits for your OK.
3. Work. Above 250k of context the hook tells Claude to finish the current step and stop.
4. Type `/end`. Claude measures the session, checks the done-when, asks you to confirm the verdict,
   writes `_agent/NEXT_SESSION.md` (gitignored) and proposes one commit message.
5. Weekly, in this repo: `/flow-review`. It reads `flow_hook.py report`, flags prompts and repos below
   threshold, proposes at most 3 changes and applies them after your OK.

Forgot `/end`? The numbers are still recorded at the next start, and the verdict question comes then.

## What you do, and how long it takes
- Per session: `/start` and `/end`, plus one answer (yes / partial / no): about 1 minute.
- Per week: `/flow-review` and up to 3 decisions: about 10 minutes.
- Commits stay manual: Claude only proposes the message.

## Install on a new machine
```bash
git clone <this repo> ~/projects/flow
~/projects/flow/scripts/install.sh --dry-run   # shows the settings.json diff and the links
~/projects/flow/scripts/install.sh             # links skills, adds hooks + FLOW_HOME, first ingest
```
Requires `python3` (standard library only). `install.sh --uninstall` removes links, hooks and
`FLOW_HOME`; the data store is kept. Settings are backed up to `settings.json.bak-flow`.
Tune with `FLOW_CTX_LIMIT` (tokens) and `FLOW_DATA` in the `env` block of `~/.claude/settings.json`.

## Commands
```bash
python3 scripts/flow_hook.py report --days 14    # per repo and per prompt, REVIEW flags
python3 scripts/flow_hook.py now                 # this folder's newest session
python3 scripts/measure.py --days 30             # one-off aggregate table, any window
python3 -m unittest discover -s tests            # all tests
```

## Privacy
This repo is public. Session data stays in `~/.local/share/flow/`. Only generic rules and
aggregate numbers are committed: no names, no home paths, no patient, lab or unpublished data.
