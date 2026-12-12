<!-- prompt: <name> v<N> (<YYYY-MM-DD>) -->
# <repo>: <one-line goal>

Goal: <what changes in the repo when this session succeeds>
Done when: <a runnable check: test command, `ls` of an artifact, `grep -c` with the expected count>
Budget: <N> tool calls, <M> subagents (smallest model that does the job)
Decision at stake: <what the user decides with the result>

Context (read only these, in this order):
- <file:section>, <fact already verified, with its source>

Skip: <what not to re-check or re-read>
Constraints: <repo rules that matter for this step>
Previous session: <verdict, calls vs budget, context at end, one lesson>
