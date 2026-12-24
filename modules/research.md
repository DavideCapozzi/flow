# Module: research (v1.1, 2026-12-18)

For hypothesis-driven repos that read literature and query public data. Read when the repo's `CLAUDE.md` or `STATE.md` names it. Core rules in `flow.md` still apply.

## 1. Hypothesis loop
- Loop H → L (literature) → D (data) → T (test) → Gate → continue · widen · pivot · stop → H. The hypothesis decides what to search; a search that cannot move a gate is skipped.
- Before each step, one line: assumption tested · decision it can change · cheapest route (+ one easier alternative) · cost · exit criterion.
- Every gate asks "is this still the right question?", not only "did the target pass?".
- Fallback ladder, cheapest first: better resolution → curated list of related candidates → pooled score → other data modality → stated negative result.

## 2. Gates
- Gate criteria are numbers written in `STATE.md` (or a ledger) **before** the data is seen; an assumption audit after the data does not count.
- Pivot or stop → blind critic (a subagent that gets the options, not the scores or your choice), then an ADR.

## 3. Light fetch
- Ladder, stop at the first rung that answers: (1) local evidence ids; (2) literature API search in title/abstract, ≤ 25 hits, abstract decides keep/drop, known-item test for the search string; (3) full text **streamed** and grepped for the sentence, store the fact + one snippet, not the file; (4) PDF/supplement only for a cited figure/table value.
- **Data: query, don't download.** Portal APIs with a subset, headers streamed, size by `curl -sI` before any download; check overlap with an atlas already queried.
- Disk budget by weight w = importance × relevance × compatibility (0 = unusable) × curation; size sets the route, not the weight. Record id, w, bytes kept, decision fed.
- Slow literature queries (> 1 min) run in background next to long runs; cap the list before launching.

## 4. Evidence and routes
- `EVIDENCE.md`: one fact per line with an id, a tag and a source; decisions cite ids.
- A negative: "not found after N searches (strings: …; depth: titles | abstracts | full text)".
- Route table per machine with the date tested, plus a blocked list with the alternative; add a line when a route is found or lost.

## 5. Questions and audits
- A question that introduces a parameter says in its first sentence what the parameter decides and what it changes on this data.
- Auditing presented results: check each model's flags against the text that presents it; dump one table's raw layout (blank vs NA, spacing) before writing cell comparisons.
- Figures for publication: what is drawn must match the numbers reported beside it (test it where it can be computed), and every new or changed figure is opened and looked at before it is handed over.
