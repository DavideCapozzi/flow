# verify: how to check this project's results

Read by the independent verifier (flow, ADR 0008). Facts only: never what an author concluded about a change. Copy to `docs/verify.md`, ≤ 15 lines.

- Paths: `R/*.R`, `src/*.py`, `config/*`
- Run: the command that runs a script here, with its environment, and the helpers that build small invented data
- Reported numbers: which files or tables hold them, and the functions that produce them, in order
- Tolerance: what must be identical, and how close the rest must be to an independent calculation
- Weak points: kinds of input that went wrong before, by kind, without naming the error found
- Data: what must not be opened or copied; use invented data unless this line allows more
