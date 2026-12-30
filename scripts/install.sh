#!/usr/bin/env bash
# Install the flow loop for the current user. Idempotent.
#   scripts/install.sh            link skills, add hooks + FLOW_HOME to ~/.claude/settings.json, first ingest
#   scripts/install.sh --dry-run  print what would change, change nothing
#   scripts/install.sh --uninstall remove the links, the hooks and FLOW_HOME (the data store is kept)
#   scripts/install.sh --data DIR  store records in DIR (a clone of the private flow-data repo): sets
#                                  FLOW_DATA and moves this machine's records file there
# Settings are backed up to ~/.claude/settings.json.bak-flow before any write.
set -euo pipefail
FLOW_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLAUDE_DIR="${CLAUDE_DIR:-$HOME/.claude}"
MODE="${1:-install}"
DATA_DIR=""
if [ "$MODE" = "--data" ]; then DATA_DIR="$(cd "${2:?--data DIR}" && pwd)"; MODE=install; fi
DRY=0; [ "$MODE" = "--dry-run" ] && DRY=1

for s in start end flow-review next-prompt; do
  link="$CLAUDE_DIR/skills/$s"
  if [ "$MODE" = "--uninstall" ]; then
    [ -L "$link" ] && { echo "unlink $link"; rm "$link"; }
    continue
  fi
  if [ -e "$link" ] && [ ! -L "$link" ]; then echo "SKIP $link exists and is not a link" >&2; continue; fi
  echo "link $link -> $FLOW_HOME/skills/$s"
  [ $DRY = 1 ] || { mkdir -p "$CLAUDE_DIR/skills"; ln -sfn "$FLOW_HOME/skills/$s" "$link"; }
done

python3 - "$CLAUDE_DIR/settings.json" "$FLOW_HOME" "$MODE" "$DATA_DIR" <<'PY'
import difflib, json, shutil, sys
from pathlib import Path
path, home, mode, data = Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
old = json.loads(path.read_text()) if path.is_file() else {}
new = json.loads(json.dumps(old))
hook = lambda sub: f'python3 "{home}/scripts/flow_hook.py" {sub}'
guard = f'python3 "{home}/scripts/guard.py" || true  # flow guard'  # || true: python exits 2 (= block) on a missing file
ours = lambda h: "flow_hook.py" in json.dumps(h) or "# flow guard" in json.dumps(h)
hooks = new.setdefault("hooks", {})
for event, command, timeout in (("SessionStart", hook("session-start"), 30), ("UserPromptSubmit", hook("prompt"), 10),
                                ("PreToolUse", guard, 5)):
    groups = [g for g in hooks.get(event, []) if not ours(g)]
    if mode != "--uninstall":
        only = {"matcher": "Bash"} if event == "PreToolUse" else {}
        groups.append({**only, "hooks": [{"type": "command", "command": command, "timeout": timeout}]})
    if groups:
        hooks[event] = groups
    else:
        hooks.pop(event, None)
if not hooks:
    new.pop("hooks")
env = new.setdefault("env", {})
if mode == "--uninstall":
    env.pop("FLOW_HOME", None)
    env.pop("FLOW_DATA", None)
else:
    env["FLOW_HOME"] = home
    if data:
        env["FLOW_DATA"] = data
if not env:
    new.pop("env")
a, b = json.dumps(old, indent=2).splitlines(), json.dumps(new, indent=2).splitlines()
diff = list(difflib.unified_diff(a, b, str(path), str(path) + " (new)", lineterm=""))
print("\n".join(diff) if diff else f"{path}: no change")
if diff and mode != "--dry-run":
    if path.is_file():
        shutil.copy2(path, str(path) + ".bak-flow")
    path.write_text(json.dumps(new, indent=2) + "\n")
PY

if [ -n "$DATA_DIR" ]; then
  OLD="${FLOW_DATA:-$HOME/.local/share/flow}"
  for f in "$OLD"/records*.jsonl; do
    [ -f "$f" ] && [ "$(dirname "$f")" != "$DATA_DIR" ] && { echo "move $f -> $DATA_DIR/"; mv -n "$f" "$DATA_DIR/"; }
  done
  export FLOW_DATA="$DATA_DIR"
fi
if [ "$MODE" = "install" ]; then
  python3 "$FLOW_HOME/scripts/flow_hook.py" ingest
  echo "done: open a new Claude Code session; the [flow] line appears at start."
fi
