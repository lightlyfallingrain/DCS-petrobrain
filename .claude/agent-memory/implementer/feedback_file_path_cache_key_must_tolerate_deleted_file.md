---
name: file-path-cache-key-must-tolerate-deleted-file
description: A cache keyed off Path(db_path).stat() for a long-lived sqlite3.Connection must catch OSError, not assume the file still exists
metadata:
  type: feedback
---

When keying a module-level cache off a `sqlite3.Connection`'s backing file (mtime/size,
since the connection object itself supports neither attribute assignment nor
`weakref`), the `Path(db_path).stat()` call must be wrapped in `try/except OSError`,
not called bare.

**Why:** found implementing `store.reader`'s WM-M11 Stage 3 resident-feature cache
(2026-12-07). `api/server.py`'s multi-theatre mode deliberately keeps a `sqlite3.
Connection` open and cached across requests even after its on-disk file is deleted/
replaced (`test_api_multi_theatre.py::test_connection_is_cached_not_reopened_per_
request` asserts exactly this: delete the file, confirm the cached connection still
answers). A bare `Path(db_path).stat()` in the new cache-key function raised
`FileNotFoundError` the moment that test ran, breaking a feature with nothing to do
with the new code's own correctness -- the whole full-suite run (609+ tests) passed
except this one, and it would not have been caught by running only the files the plan
named. Full-suite runs after touching any shared low-level primitive (`store.reader`
here) are what catch this, not the plan's own test-impact list.

**How to apply:** when adding any cache/memo keyed by a connection's file path (this
project's one precedent so far), treat `stat()` failing as "no cache available" and
fall through to the uncached path -- the same posture as an in-memory (`:memory:`)
connection, never an exception that propagates past the optimization and breaks an
otherwise-unrelated caller.
