#!/usr/bin/env bash
# Bring a repo under flow: tracked progress.json, local _agent/, privacy check by visibility. Idempotent.
#   scripts/init.sh <repo-dir>     never commits, never pushes, never changes GitHub: prints the commands
set -euo pipefail
FLOW_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$(cd "${1:?usage: init.sh <repo-dir>}" && pwd)"
cd "$REPO"
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || { echo "not a git repo: $REPO" >&2; exit 1; }
URL="$(git remote get-url origin 2>/dev/null || true)"
ID="$(printf '%s' "$URL" | sed -E 's#^(git@[^:]+:|https?://[^/]+/)##; s#\.git/?$##')"
VIS="unknown"
if [ -n "$ID" ] && command -v gh >/dev/null && [ -z "${FLOW_OFFLINE:-}" ]; then
  read -r VIS OWNER < <(timeout 10 gh repo view "$ID" --json visibility,owner \
    -q '.visibility + " " + .owner.login' 2>/dev/null || echo "unknown unknown")
  ME="$(timeout 10 gh api user -q .login 2>/dev/null || echo unknown)"
  if [ "$OWNER" != unknown ] && [ "$ME" != unknown ] && [ "$OWNER" != "$ME" ]; then
    echo "STOP: $ID belongs to $OWNER; flow manages only your own repos." >&2; exit 1
  fi
fi

if [ ! -f progress.json ]; then
  python3 - "$FLOW_HOME/templates/progress.json" "$(basename "$REPO")" <<'PY'
import datetime, json, sys
p = json.load(open(sys.argv[1]))
p["title"], p["updated"] = sys.argv[2], datetime.date.today().isoformat()
open("progress.json", "w").write(json.dumps(p, indent=2, ensure_ascii=False) + "\n")
PY
  echo "created progress.json (fill it: a /start session can migrate the old state file)"
fi
grep -qxF '_agent/' .gitignore 2>/dev/null || { echo '_agent/' >> .gitignore; echo "added _agent/ to .gitignore"; }
mkdir -p _agent
if git check-ignore -q progress.json; then echo "WARNING: progress.json is gitignored here; it must be tracked" >&2; fi

PUBLIC=""; [ "$VIS" = "PUBLIC" ] && PUBLIC="--public"
python3 "$FLOW_HOME/scripts/progress.py" check progress.json $PUBLIC || true
echo "repo: ${ID:-no remote} · visibility: $VIS"
[ "$VIS" = "PUBLIC" ] && echo "public repo: every field of progress.json is public. Sensitive state → make it private: gh repo edit $ID --visibility private --accept-visibility-change-consequences"
[ -n "$ID" ] && echo "for dashboard decisions (once): gh label create decision -R $ID --color 5319e7 --description 'answered in the flow dashboard'"
echo "then commit progress.json and .gitignore yourself."
