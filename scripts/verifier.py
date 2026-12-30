"""When the independent verifier is due (ADR 0008): decided by the files changed, never by the session's judgement.

A project opts in with docs/verify.md, whose line `Paths: R/*.R, config/*` names the files that can change a number,
a method or a result ("*" also matches "/"). Due = the session changed one of them, committed or not, and no verifier
run was recorded after the last change. Used by `flow_hook.py now` (/end).
"""

import datetime as dt
import fnmatch
import re
import subprocess
from pathlib import Path

PROJECT_FILE = Path("docs") / "verify.md"
PATHS = re.compile(r"^[-\s]*Paths:\s*(.+)$", re.M)
CODE = re.compile(r"\.(r|rmd|qmd|py|ipynb|jl|sql)$", re.I)  # without a project file: code that may produce results
TESTS = re.compile(r"(^|/)tests?/")


def git(cwd, *args):
    """NUL-separated output of a git command as a list, or None when git fails."""
    try:
        r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return [x.strip("\n") for x in r.stdout.split("\0") if x.strip("\n")] if r.returncode == 0 else None


def changed_files(root, start):
    """Repo-relative files changed since `start` (ISO time): uncommitted, untracked and in the commits of HEAD."""
    out = set()
    for args in (["diff", "--name-only", "-z", "HEAD"], ["ls-files", "--others", "--exclude-standard", "-z"],
                 ["log", f"--since={start}", "--name-only", "--format=", "-z"] if start else None):
        out.update((git(root, *args) if args else None) or [])
    return sorted(out)


def globs(text):
    """Patterns of the `Paths:` line, [] without one."""
    m = PATHS.search(text)
    return [p for p in (x.strip(" `") for x in m.group(1).split(",")) if p] if m else []


def newer(path, ts):
    """The file changed after the ISO time `ts` (local); a deleted file did not."""
    try:
        return path.stat().st_mtime > dt.datetime.fromisoformat(ts).timestamp()
    except OSError:
        return False


def state(cwd, start, verified=None, results=True):
    """(state, files). due: changed files that no recorded run covers · done · skip: nothing to verify ·
    no file: code changed in a repo that holds results (`results`) but has no docs/verify.md ·
    no paths: the project file has no usable `Paths:` line."""
    top = git(cwd, "rev-parse", "--show-toplevel")
    if not top:
        return "skip", []
    root = Path(top[0])
    files = changed_files(root, start)
    if not (root / PROJECT_FILE).is_file():
        code = [f for f in files if CODE.search(f) and not TESTS.search(f)]
        return ("no file", code) if results and code else ("skip", [])
    pats = globs((root / PROJECT_FILE).read_text(errors="replace"))
    if not pats:
        return "no paths", []
    hit = [f for f in files if any(fnmatch.fnmatchcase(f, p) for p in pats)]
    if not hit:
        return "skip", []
    left = [f for f in hit if newer(root / f, verified)] if verified else hit
    return ("due", left) if left else ("done", hit)


def text(st, files):
    names = ", ".join(files[:4]) + (f" and {len(files) - 4} more" if len(files) > 4 else "")
    return {"due": f"verify: due ({names})", "done": "verify: done", "skip": "verify: skip",
            "no file": f"verify: no {PROJECT_FILE} (code changed: {names})",
            "no paths": f"verify: {PROJECT_FILE} has no Paths: line"}[st]
