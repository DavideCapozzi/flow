# Lesson notebook format

Each repo keeps a `LESSONS.md` (copy `templates/LESSONS.md`). One lesson per line, fields in this
order, separated by ` · `. Append only; never rewrite evidence. Read it only at handoff and at
consolidation, never at session start.

```
- <date> · <repo> · s<n> · class: <class> · trigger: <what was being done> · evidence: <what happened, with a unit> · change: <the process edit> · check: <how to verify it is applied> · scope: <G|P|G? (condition)> · seen: <n> · status: <status>
```

| field | rule |
|---|---|
| date | absolute, `YYYY-MM-DD` |
| repo | the repo's short name |
| session | `s<n>`, the session number in that repo |
| class | one of: `environment`, `network`, `state-drift`, `prompt`, `long-run`, `research`, `review`, `cost`, `git`, `privacy`, `tooling` |
| trigger | the activity, generic: "curl loop over a full-text API", not the dataset name |
| evidence | the observed cost with a unit: calls, s, min, MB, files, sessions. `unknown` if not measured |
| change | one concrete edit to the process |
| check | a test that shows the change is applied: a grep with expected count, a line in the reply, an `ls` |
| scope | `G` any repo · `P` this repo only · `G? (condition)` general when the condition holds |
| seen | how many sessions hit it; raise it instead of adding a duplicate line |
| status | `new` · `flow.md §n` · `module:<name> §n` · `repo` (P rule in the repo's own files) · `dropped: <reason>` · `merged: <date/id>`; add `(flow@<sha>)` once consolidated |

## Privacy (flow is public)

Lesson text must survive being published: no people's names, no user names or home paths
(write `~`), no lab, patient or unpublished data, no dataset or target names that reveal
unpublished work. Make the example generic ("a public atlas", "a target gene").
`scripts/collect.sh` blocks lines that match the built-in patterns or the private list in
`~/.config/flow/private_terms` (one extended regex per line; that file is never committed).

## Life of a lesson

1. **Notice.** The `Flow:` line of a reply names evidence and a change. If the change is kept,
   the handoff appends a lesson line with `status: new`.
2. **Recur.** Same lesson again: raise `seen`, do not add a line.
3. **Collect.** `scripts/collect.sh` gathers every `LESSONS.md` and `notes/RETRO.md` into
   `inbox/<date>.md` (gitignored) and stops on private lines.
4. **Consolidate** (in the flow repo): promote when `seen ≥ 2`, or when the user confirms, or
   when one occurrence cost ≥ 1 session. `G` → `flow.md`; `G?` → a module; `P` → stays in the
   repo. Copy the line into `lessons/<repo>.md` with its new status and `flow@<sha>`.
5. **Leave a pointer.** In the repo, change the line's status to the destination; never delete
   it. The evidence behind every rule stays findable.
