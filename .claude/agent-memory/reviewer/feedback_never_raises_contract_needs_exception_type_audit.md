---
name: never-raises-contract-needs-exception-type-audit
description: a module docstring claiming "never raises" over untrusted file content (BL-15 Stage 4's compute_mission_file_result) caught zipfile.BadZipFile but not the decompression-time exceptions (NotImplementedError, RuntimeError) a crafted/corrupted zip entry triggers -- reproduced live, would permanently kill an unguarded receive-loop thread
metadata:
  type: feedback
---

When a module's own docstring/comment states "never raises" (this project's standing posture for
anything on a receive-loop or receiver thread with no surrounding try/except), **don't just check
that an `except` clause exists -- check that its exception-type tuple actually covers every failure
mode the underlying library call can produce**, not just the one the author happened to think of
(usually the error raised at *construction*/*open* time, not at *read*/*decompress* time).

**What happened (BL-15 Stage 4, 2026-12-05):** `aircraft-layer/src/collector/mission_file.py`'s
`compute_mission_file_result` validates a `.miz`'s zip-ness via `zipfile.ZipFile(...).namelist()`
(construction-time: succeeds even for an entry with an unsupported compression method or password
protection -- `namelist()` never decompresses anything). The actual hash
(`mission_key_from_bytes`) then calls `archive.read(member)`, which **does** decompress, and raises
`NotImplementedError` ("compression method is not supported") or `RuntimeError` (encrypted, no
password) for exactly the kind of malformed/exotic zip a third-party/community `.miz` file could be.
The only `except` in the call chain caught `(MissionFileError, zipfile.BadZipFile)` -- the
construction-time exception type, not the read-time ones. Two of the three call sites to
`mission_key_from_bytes` weren't wrapped in any `try` at all. Reproduced directly: a hand-crafted
zip with its compression-method field patched to 99 opens and lists cleanly, then crashes
`compute_mission_file_result(None, temp_path)` with an uncaught `NotImplementedError`. The caller,
`MissionStartReceiver.serve_forever`'s `while True: ... self._handle_datagram(data)` loop, has no
try/except around that call -- an uncaught exception there ends the (daemon) receive thread
permanently, silently, for the rest of the process's life.

**Why this matters generically**: this project's recurring "never raises" posture (receiver
threads, `_handle_datagram`-shaped functions) is usually enforced by one `except` clause near the
construction/parse call, and reviewers (including a prior pass on this exact file) read that clause
and move on. The gap is specifically at the boundary between "does this open/parse" (cheap,
checked early) and "does every byte of it decode/decompress cleanly" (expensive, often deferred to
a later call the `except` doesn't reach). `zipfile` is one instance; the same shape applies to any
library whose "is this valid" check and "process the content" call are two different functions with
two different exception surfaces (e.g. a JSON/XML parser that validates structure but defers
value-decoding, or an image/audio library that opens a header successfully before a decode call
fails).

**How to apply**: when reviewing a "never raises" contract over untrusted file/zip/archive content,
(1) find every call into the library that could decompress/decode bytes, not just the one that
opens/lists/validates; (2) check the library's own docs or source for every documented exception
type that call can raise, not just the one a quick test produces; (3) if feasible, reproduce by
crafting a malformed input (patching a compression-method byte, as done here, is cheap and
convincing) rather than trusting the `except` tuple by inspection alone -- this is exactly the
"verify by mutation" standing habit (reviewer's own memory on this), applied to exception types
instead of test assertions.
