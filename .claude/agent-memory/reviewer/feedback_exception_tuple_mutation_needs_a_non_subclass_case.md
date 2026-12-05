---
name: exception-tuple-mutation-needs-a-non-subclass-case
description: Mutating an exception-catching tuple by deleting one named entry can silently pass because stdlib exceptions overlap by inheritance (NotImplementedError is a RuntimeError) -- BL-15 Stage 4 re-review, mission_file.py's _DECOMPRESSION_ERRORS.
metadata:
  type: feedback
---

Re-reviewing the BL-15 Stage 4 fix for `compute_mission_file_result`'s "never raises" contract
(see [[never-raises-contract-needs-exception-type-audit]] for the original finding), I verified by
mutation per [[closing-a-required-fix-needs-the-same-independence-as-finding-it]]: deleted
`NotImplementedError` from `_DECOMPRESSION_ERRORS` (`aircraft-layer/src/collector/mission_file.py`)
and re-ran the two tests that exercise the reviewer's own crafted zip (compression-method byte
patched to 99). **Both still passed.** Not because the catch was redundant by design -- because
`NotImplementedError` is a subclass of `RuntimeError` in the Python stdlib hierarchy, and
`RuntimeError` was still in the tuple. An `except` clause matches by `isinstance`, so a tuple
containing a type and one of its ancestors is not wrong, but a mutation that deletes only the
subclass entry proves nothing: the except still fires via the ancestor.

**The fix was still correct** -- I confirmed it by finding an independent failure mode the deleted
entry does *not* share a lineage with: a zip with its general-purpose bit flag's encryption bit set
(simulating a password-protected entry) raises a **plain** `RuntimeError`, not a
`NotImplementedError`, and that case is what actually needs the `RuntimeError` entry on its own
merits. That mutation was discriminating; the first one was not.

**How to apply:** when mutating one entry out of an exception tuple to verify a test's bite, check
the stdlib exception hierarchy first (`NotImplementedError`/`RuntimeError`,
`ConnectionError`/`OSError`, `FileNotFoundError`/`OSError`, etc. are the common surprise pairs). If
the tuple holds both a type and its ancestor, deleting only the subclass will pass every time
regardless of whether the subclass entry is load-bearing -- the mutation has to either delete the
ancestor too, or use a crafted input that triggers a sibling/unrelated exception type to get a real
signal. A green result after a non-discriminating mutation is not evidence of a gap; it is evidence
the mutation chose the wrong entry to drop.
