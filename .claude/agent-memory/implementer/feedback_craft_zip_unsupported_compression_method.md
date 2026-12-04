---
name: craft-zip-unsupported-compression-method
description: to make zipfile.read() raise NotImplementedError for a test fixture, patch the compression-method field in BOTH the local file header and the central directory record -- patching only one leaves the other still readable
metadata:
  type: feedback
---

**When crafting a test `.miz`/zip fixture whose entry opens/lists cleanly but fails only on
`archive.read(member)`** (BL-15 Stage 2 Stage 4 review fix, 2026-12-05, `collector/mission_file.py`):
CPython's `zipfile.ZipFile.read()` re-reads the compression method from the **central directory**
record, not the local file header, when opening the `ZipExtFile` for decompression. Patching only
the local header's compression-method field (offset 8 from `PK\x03\x04`) leaves the entry readable
-- you must also patch the **central directory**'s copy (offset 10 from `PK\x01\x02`) to the same
unsupported value for `archive.read()` to actually raise `NotImplementedError`.

**How to apply:** for a freshly-written zip where the target member (e.g. `"mission"`) was the
*first* `archive.writestr(...)` call, its local header is the file's very first 4 bytes and its
central directory record is the first `PK\x01\x02` occurrence -- both are then trivial to locate and
patch with `bytearray`/`bytes.index`. Confirmed live: patching only one of the two headers produces
a fixture that either fails at `namelist()` time (wrong -- defeats the point of reproducing a
decompression-time-only failure) or doesn't fail at all.

Related: `.claude/agent-memory/reviewer/feedback_never_raises_contract_needs_exception_type_audit.md`
(the defect this fixture reproduces) and `.claude/agent-memory/implementer/feedback_worktree_missing_venv.md`
(the same session's venv workaround).
