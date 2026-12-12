#!/usr/bin/env python3
"""progress.json: the one tracked state file of a repo managed by flow (schema 1). Stdlib only.

  python3 scripts/progress.py check [PATH] [--public]   schema errors + privacy hits; exit 1 on any
  python3 scripts/progress.py summary [PATH]           one line: phase, progress %, next, open decisions

Read by the flow hooks, written by Claude at /end, read by the dashboard. Decisions taken in the
dashboard come back as GitHub issues labelled `decision`; Claude applies them and edits this file.
Privacy: in a public repo every text field is public. Built-in patterns plus the private list in
~/.config/flow/private_terms (one extended regex per line, never committed) flag text that must be
reworded, or the repo made private.
"""

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

STATUSES = ("todo", "active", "done")
LIMITS = {"next": 5, "milestones": 20, "decisions": 10, "text": 300}
PRIVATE_TERMS = Path.home() / ".config" / "flow" / "private_terms"
BUILTIN = {  # pattern -> why it is sensitive in a public file
    r"/home/[\w.-]+|/Users/[\w.-]+": "home path",
    r"[\w.+-]+@[\w-]+\.[\w.]+": "email address",
    r"\b(patient|paziente|pz)[\s_-]*\d+": "patient identifier",
    r"\b(GSE|GSM|EGA[SD]|phs)\d{3,}": "dataset accession (unpublished use?)",
    r"\b(unpublished|confidential|embargo|riservat)": "marked confidential",
    r"\b(ghp|github_pat|sk-ant|sk)-?[A-Za-z0-9_]{20,}": "token or key",
}


def is_date(s):
    try:
        dt.date.fromisoformat(s)
        return True
    except (TypeError, ValueError):
        return False


def schema_errors(p):
    e = []
    if not isinstance(p, dict):
        return ["top level must be an object"]
    if p.get("schema") != 1:
        e.append("schema must be 1")
    for key in ("title", "phase"):
        if not isinstance(p.get(key), str) or not p.get(key):
            e.append(f"{key}: non-empty string required")
    if not is_date(p.get("updated")):
        e.append("updated: YYYY-MM-DD required")
    ms = p.get("milestones")
    if not isinstance(ms, list) or not ms:
        e.append("milestones: non-empty list required")
        ms = []
    for i, m in enumerate(ms):
        if not isinstance(m, dict) or not m.get("name") or m.get("status") not in STATUSES:
            e.append(f"milestones[{i}]: name and status in {STATUSES} required")
        elif not isinstance(m.get("weight", 1), (int, float)) or m.get("weight", 1) <= 0:
            e.append(f"milestones[{i}].weight must be > 0")
    if not isinstance(p.get("next"), list) or not all(isinstance(x, str) for x in p.get("next", [])):
        e.append("next: list of strings required")
    h = p.get("handoff")
    if not isinstance(h, dict) or not h.get("goal") or not h.get("done_when"):
        e.append("handoff: goal and done_when required")
    elif not isinstance(h.get("budget"), int) or h["budget"] <= 0:
        e.append("handoff.budget: positive integer (tool calls) required")
    ids = set()
    for i, d in enumerate(p.get("decisions", [])):
        if not isinstance(d, dict) or not d.get("id") or not d.get("question"):
            e.append(f"decisions[{i}]: id and question required")
            continue
        if d["id"] in ids:
            e.append(f"decisions[{i}]: duplicate id {d['id']}")
        ids.add(d["id"])
        if not isinstance(d.get("options"), list) or len(d["options"]) < 2:
            e.append(f"decisions[{i}]: at least 2 options")
        if d.get("due") is not None and not is_date(d["due"]):
            e.append(f"decisions[{i}].due: YYYY-MM-DD or null")
        if d.get("answer") is not None and d["answer"] not in d.get("options", []):
            e.append(f"decisions[{i}].answer must be one of the options or null")
    for key in ("next", "milestones", "decisions"):
        if isinstance(p.get(key), list) and len(p[key]) > LIMITS[key]:
            e.append(f"{key}: at most {LIMITS[key]} items")
    for path, text in texts(p):
        if len(text) > LIMITS["text"]:
            e.append(f"{path}: longer than {LIMITS['text']} characters")
    return e


def texts(obj, path=""):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from texts(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from texts(v, f"{path}[{i}]")


def private_patterns(extra=PRIVATE_TERMS):
    pats = dict(BUILTIN)
    if extra.is_file():
        for line in extra.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                pats[line.strip()] = "private term list"
    return pats


def privacy_hits(p, patterns=None):
    """[(field, why)] without echoing the matched text (the output may land in logs)."""
    hits = []
    for pat, why in (patterns or private_patterns()).items():
        rx = re.compile(pat, re.I)
        hits += [(path, why) for path, text in texts(p) if rx.search(text)]
    return hits


def percent(p):
    ms = p.get("milestones") or []
    total = sum(m.get("weight", 1) for m in ms)
    done = sum(m.get("weight", 1) for m in ms if m.get("status") == "done")
    return round(100 * done / total) if total else 0


def summary(p):
    open_d = [d["id"] for d in p.get("decisions", []) if d.get("answer") is None]
    nxt = (p.get("next") or ["-"])[0]
    return (f"{p.get('title')}: {p.get('phase')}, {percent(p)}% done (updated {p.get('updated')}); "
            f"next: {nxt}; open decisions: {', '.join(open_d) or 'none'}")


def load(path):
    return json.loads(Path(path).read_text())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("check", "summary"))
    ap.add_argument("path", nargs="?", default="progress.json")
    ap.add_argument("--public", action="store_true", help="the repo is public: privacy hits are errors")
    a = ap.parse_args(argv)
    try:
        p = load(a.path)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"{a.path}: cannot read ({type(exc).__name__}: {exc})")
        return 1
    if a.cmd == "summary":
        print(summary(p))
        return 0
    errors = schema_errors(p)
    hits = privacy_hits(p)
    for err in errors:
        print(f"SCHEMA {err}")
    for field, why in hits:
        print(f"{'PRIVACY' if a.public else 'privacy-note'} {field}: {why}")
    bad = errors or (a.public and hits)
    print(f"{a.path}: {'FAIL' if bad else 'OK'} ({len(errors)} schema, {len(hits)} privacy{' (public repo)' if a.public else ''})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
