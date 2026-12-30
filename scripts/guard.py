#!/usr/bin/env python3
"""PreToolUse hook on Bash: stops the two commands flow forbids, and says what to use instead (ADR 0007).

  find /      a search from the filesystem root runs past the timeout
  pkill -f    matches by command line, so it can kill the wrong process, the calling shell included

Only the command word counts: the same text inside quotes, a heredoc, a grep or an echo passes. Not seen, on purpose:
commands inside a quoted string ("$(...)", bash -c '...'). It is a reminder, not a security barrier: whatever it
cannot parse passes, and install.sh adds `|| true`, so a missing or broken script never blocks a command.
stdin = hook payload; a stop is JSON on stdout with exit 0 (permissionDecision deny), a pass prints nothing.
"""

import json
import re
import shlex
import sys

HEREDOC = re.compile(r"(?<!<)<<(?!<)-?[ \t]*(['\"]?)(\w+)\1([^\n]*)\n.*?(?:^[ \t]*\2[ \t]*$|\Z)", re.S | re.M)
COMMENT = re.compile(r"^[ \t]*#.*$", re.M)
WRAPPERS = {"sudo", "timeout", "nohup", "time", "nice", "env", "command", "exec", "xargs"}
KEYWORDS = {"do", "then", "else", "if", "while", "until", "!", "{"}
SKIP = re.compile(r"-.*|\d+(\.\d+)?[smhd]?|\w+=.*", re.S)  # what may stand between a wrapper and its command
FULL = re.compile(r"-[0-9a-z]*f[a-z]*|--full")
FIND = "find / searches the whole disk and times out: name the folders (find ~/projects ..., or command -v for a program)."
PKILL = "pkill -f can match the wrong process: list with pgrep -af <pattern>, then kill <PID>."


def commands(text):
    """The simple commands of a shell text, as lists of words."""
    lex = shlex.shlex(COMMENT.sub("", HEREDOC.sub(r"\3\n", text)).replace("\\\n", " "), posix=True, punctuation_chars=";&|()\n")
    lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
    words = []
    for w in lex:
        if w and not w.strip(";&|()\n"):
            yield words
            words = []
        else:
            words.append(w)
    yield words


def verdict(text):
    """Why the command is stopped, or None."""
    if "find" not in text and "pkill" not in text:
        return None
    for words in commands(text):
        while words and (words[0] in WRAPPERS | KEYWORDS or SKIP.fullmatch(words[0])):
            words = words[1:]
        if not words:
            continue
        name, args = words[0].rsplit("/", 1)[-1], words[1:]
        if name == "find":
            while args and args[0] in ("-H", "-L", "-P"):
                args = args[1:]
            for a in args:
                if a.startswith(("-", "!")):
                    break  # the paths come before the first test
                if a == "/":
                    return FIND
        if name == "pkill" and any(FULL.fullmatch(a) for a in args):
            return PKILL
    return None


def main():
    try:
        why = verdict(json.load(sys.stdin)["tool_input"]["command"])
    except Exception:  # a guard that fails lets the command through
        why = None
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": f"[flow] {why}"}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
