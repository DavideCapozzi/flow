#!/usr/bin/env bash
# Runs collect.sh on the fixture: expects 2 blocked lines (home path, e-mail + private term), exit 2,
# clean lines kept, dirty lines absent from the inbox.
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
FLOW_ROOT="$here/fixtures/projects" FLOW_PRIVATE="$here/fixtures/private_terms" \
  "$here/../scripts/collect.sh" "$tmp" 2> "$tmp/err"; rc=$?
inbox=$(ls "$tmp"/*.md)
fail=0
[ "$rc" -eq 2 ] || { echo "FAIL exit $rc, want 2"; fail=1; }
[ "$(grep -c BLOCKED "$tmp/err")" -eq 2 ] || { echo "FAIL blocked count"; cat "$tmp/err"; fail=1; }
[ "$(grep -c '^- 2026' "$inbox")" -eq 2 ] || { echo "FAIL lesson lines"; fail=1; }
grep -q 'background queries' "$inbox" || { echo "FAIL clean RETRO line missing"; fail=1; }
grep -qE 'user1|example\.org|ProjectZeta' "$inbox" && { echo "FAIL dirty line leaked"; fail=1; }
[ $fail -eq 0 ] && echo "PASS collect.sh: exit 2, 2 blocked, clean lines kept" || exit 1
