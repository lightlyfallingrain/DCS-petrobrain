# BL-17 Stage 11 performance and security

Performance & Security · `8c4b7bb8c036477b32ddddc9f9bb6681e83139f8` · **APPROVED**

**Performance approved.** Startup drops the Markdown scan and extends an already loaded rule file. The poll loop drops its per-aircraft sequence filtering. A table reads one cockpit snapshot when needed and takes a fresh one after a wait as before. Origin lookup scans outstanding entries during an active simulated run and adds no simulator I/O. Tests exercised FIFO ordering, snapshots, retries and rollover. A persistent write failure can delay later tables and repeated events can accumulate behind it. This follows the accepted FIFO semantics. The shipped handlers enqueue fixed-size tables on discrete events and mission reset clears the backlog. No measured live latency claim.

**Security approved.** Lua retains its existing sandbox and budgets, named effector checks and finite timing bounds. Trigger provenance stays in the host context and is cleared by `finally`. Independent dispatch tests covered error cleanup, delayed events and concurrent writes. The roadmap gate still matches exact IDs. No new dependencies, network paths or access privileges.

Independent checks at this revision passed 218 focused tests, the standalone roadmap gate, Bash syntax and `git diff --check`. No required findings. Proceed to DoD.
