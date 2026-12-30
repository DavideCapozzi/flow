#!/usr/bin/env python3
"""Test for scripts/guard.py: python3 tests/test_guard.py"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "guard.py"
sys.path.insert(0, str(SCRIPT.parent))
import guard  # noqa: E402


class GuardTest(unittest.TestCase):
    def test_stops_find_root(self):
        for cmd in ("find / -name x", "find / -name x 2>/dev/null | head", "cd /tmp && sudo -n find -L / -name x",
                    "timeout 60 find / -type f", "X=$(find / -name x)", "ls\nfind /etc / -name x",
                    "for i in 1; do find / -name $i; done", "# it's a search\n/usr/bin/find / -name x"):
            self.assertEqual(guard.verdict(cmd), guard.FIND, cmd)

    def test_stops_pkill_full(self):
        for cmd in ("pkill -f server.py", "sleep 1; pkill -9 -f 'a b'", "pkill -9f x || true", "pkill --full x"):
            self.assertEqual(guard.verdict(cmd), guard.PKILL, cmd)

    def test_passes_named_folders_and_names(self):
        for cmd in ("find ./x -name y", "find ~/projects -name y", "find . -path / -prune", "find /home/u -name '*.py'",
                    "pkill firefox", "pkill -u freddy", "pgrep -af server", "ls / && find . -type f"):
            self.assertIsNone(guard.verdict(cmd), cmd)

    def test_passes_quoted_text(self):
        for cmd in ("grep -rn 'find /' flow.md", 'grep -c "pkill -f" notes.md', "echo find / pkill -f",
                    "cat > a.md <<'EOF'\nfind / -name x\npkill -f y\nEOF\nls", "python3 - <<E\nit's\nfind /\nE",
                    "git log --grep='a; find / b'"):
            self.assertIsNone(guard.verdict(cmd), cmd)
        self.assertEqual(guard.verdict("cat <<EOF > a\nx\nEOF\nfind / -name x"), guard.FIND)  # after the heredoc

    def run_hook(self, stdin):
        return subprocess.run([sys.executable, str(SCRIPT)], input=stdin, capture_output=True, text=True)

    def test_hook_format(self):
        p = self.run_hook(json.dumps({"tool_name": "Bash", "tool_input": {"command": "find / -name x"}}))
        out = json.loads(p.stdout)["hookSpecificOutput"]
        self.assertEqual((p.returncode, out["hookEventName"], out["permissionDecision"]), (0, "PreToolUse", "deny"))
        self.assertIn("find ~/projects", out["permissionDecisionReason"])

    def test_failure_lets_the_command_through(self):
        for stdin in ("", "not json", "{}", json.dumps({"tool_input": {"command": "find / 'open quote"}})):
            p = self.run_hook(stdin)
            self.assertEqual((p.returncode, p.stdout), (0, ""), stdin)


if __name__ == "__main__":
    unittest.main()
