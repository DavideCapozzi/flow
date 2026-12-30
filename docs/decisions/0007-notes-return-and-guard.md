# ADR 0007 — Notes that return, repeated problems become checks, a small guard

Date: 2026-12-30 · Status: accepted · Extends ADR 0005 and ADR 0006 (retro and its filter).

## Context
- Sessions left about 190 notes, but only the retro filter and the review read them: the same problem was met and noted again.
- The largest repo's notes are about 2k tokens: a short list is enough, no ranking. The session knows its goal and judges.

## Decisions
1. **`flow_hook.py notes`**: notes of the current repo only, newest first, copies merged (overlap ≥ 0.5), at most 40 and 7.5 kB.
   `/start` reads them and reports at most 3 that change how the goal is done. They stay in the private store.
2. **`seen before`**: storing a note prints the most similar one left by another session of the repo. Similarity = shared
   words cut to 6 letters, without common words (Jaccard), threshold 0.21, chosen by reading the 24 closest pairs: nearly all
   at or above it are the same problem, most below only share a topic. `/end` then proposes a check that fails on the known
   error, not a rule; no extra question in a smooth session.
3. **`guard.py`**, PreToolUse on Bash: stops `find /` and `pkill -f` (5 uses each in ~5,100 calls) and names the alternative.
   Only the command word counts, quoted text and heredocs pass. It fails open, also when the file is missing. Git writes are
   left out: none was found unasked.
4. **Metric `repeat`**: among sessions that left a note, the share whose note an earlier session of the repo had already left.
   Baseline: 9% (122 sessions), 7% in the last 44.

## Limits
- `repeat` starts below the 10-point move that counts as a change (ADR 0006): the report can show it getting worse, not better.
  Read the counts. It also rises by itself as the notes grow.
- The threshold is fitted on few pairs; a wrong match costs one line. Commands inside a quoted string escape the guard.

Sources: pstack (`/correct`: an error counts from the second time, and is fixed at the highest level that works; a rule made
structural is removed).
