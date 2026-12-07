---
name: plan-test-list-vs-prose-conflict
description: when a plan's Stage test-list phrase conflicts with that same plan's own earlier prose about the mechanism, trust the prose and flag the reading in the report
type: feedback
---

BL-15 Stage 2 Stage 4 (`plans/bl15-mission-start/plan-stage2.md`) specified the key-fallback
mechanism twice: once in prose ("if that path is missing or unreadable [or not a valid zip], key
from the cached temp copy's own entries instead" -- three conditions), and once in a Stage's test
list ("oversized, non-zip, missing entry, non-`.miz`, directory -> mission_file_error, key null" --
five conditions, phrased ambiguously as to which file -- original or temp copy -- they apply to).
Applying the five-condition list to the *original* file would mean a merely-odd original (missing
one of the three hashed zip members, which the hash algorithm itself already tolerates by design)
produces an error and a null key even though the temp copy -- the file actually being served -- is
perfectly valid. That contradicts the shape the plan's own data model assumes elsewhere (a result
object whose `key`/`data`/`error` fields are never independently `None`).

**Why:** a test list in a plan is the architect's summary of what to cover, written in prose
alongside (and sometimes looser than) the mechanism description that precedes it. When the two
disagree, the earlier, more deliberate mechanism description is more likely to be the actual
intent -- a test list is easy to write loosely ("these five bad-file shapes should all misbehave
the same way") without re-deriving which file each condition was meant to apply to.

**How to apply:** when a Stage's test list and the same plan's own prose about a mechanism seem to
require different behaviour, re-derive from the prose and the data model's own invariants (what
must `key`/`data`/`error` mean together), implement that, and write the test list's intent as best
understood -- but say so explicitly in the implementation note under "Deviations from the plan,
with reasons," quoting both the prose and the test-list phrase, and explain which invariant made
the chosen reading necessary. Do not silently pick one; do not block on it either (root `AGENTS.md`
escalation rules: a local, reversible call like this is not an escalation-worthy fork). See
`plans/bl15-mission-start/implementation-stage2.md`'s own "Stage 4" section for the worked example.
