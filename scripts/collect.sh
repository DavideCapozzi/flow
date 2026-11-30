#!/usr/bin/env bash
# Collect lesson notebooks from local repos into one review file, with a privacy gate.
# Usage: scripts/collect.sh [out_dir]          (default out_dir: <flow>/inbox)
# Env:   FLOW_ROOT      parent folder of the repos   (default ~/projects)
#        FLOW_EXTRA     extra notebook paths, colon-separated
#        FLOW_PRIVATE   private regex list, one per line (default ~/.config/flow/private_terms)
# Exit:  0 clean · 2 private lines blocked (they are left out and listed on stderr) · 1 error
set -euo pipefail
export LC_ALL=C
here="$(cd "$(dirname "$0")/.." && pwd)"
root="${FLOW_ROOT:-$HOME/projects}"
private="${FLOW_PRIVATE:-$HOME/.config/flow/private_terms}"
out_dir="${1:-$here/inbox}"
mkdir -p "$out_dir"
out="$out_dir/$(date +%F).md"

# Built-in patterns: home paths, e-mail addresses, patient/lab/unpublished wording.
builtin='(/home/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+|[A-Za-z]:\\Users\\|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|\b(patient|patients|paziente|pazienti|unpublished|non pubblicat|lab data|dati di laboratorio|MRN|date of birth)\b)'
patterns=$(mktemp); trap 'rm -f "$patterns"' EXIT
printf '%s\n' "$builtin" > "$patterns"
[ -f "$private" ] && grep -vE '^\s*(#|$)' "$private" >> "$patterns" || true

files=()
for f in "$root"/*/LESSONS.md "$root"/*/notes/RETRO.md; do [ -f "$f" ] && files+=("$f"); done
IFS=':' read -ra extra <<< "${FLOW_EXTRA:-}"
for f in "${extra[@]}"; do [ -n "$f" ] && [ -f "$f" ] && files+=("$f"); done
[ ${#files[@]} -eq 0 ] && { echo "collect: no notebooks under $root" >&2; exit 1; }

blocked=0; kept=0
{
  echo "# Inbox $(date +%F)"
  echo
  for f in "${files[@]}"; do
    rel="${f#"$root"/}"
    echo "## $rel"
    n=0
    while IFS= read -r line; do
      n=$((n+1))
      case "$line" in "- "*|"| "*) ;; *) continue ;; esac
      case "$line" in *"(flow@"*) continue ;; esac   # already consolidated
      if printf '%s\n' "$line" | grep -qiEf "$patterns"; then
        echo "collect: BLOCKED $rel:$n" >&2; blocked=$((blocked+1))
      else
        printf '%s\n' "$line"; kept=$((kept+1))
      fi
    done < "$f"
    echo
  done
} > "$out.tmp"
awk '/^(- |\| )/ { if (seen[$0]++) next } { print }' "$out.tmp" > "$out" && rm -f "$out.tmp"
echo "collect: ${#files[@]} files, $kept lines kept, $blocked blocked → $out" >&2
[ "$blocked" -eq 0 ] || exit 2
