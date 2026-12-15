---
name: deep-json-nesting-not-a-crash-here
description: Deeply nested JSON bodies are not a RecursionError path on this project's Python 3.14 venvs or Node -- measured, so do not re-raise it as a finding without a new measurement
metadata:
  type: project
---

Measured 2026-12-15 (MI-10 security pass, `plans/kneeboard-sync/mi10-security.md`):
`json.loads("[" * 100000 + "]" * 100000)` parses without error on mission-interpreter's venv
(Python 3.14.11), and `json.dumps` of a 5 000-deep value works. Node 26 `JSON.parse` handles
30 000 levels (the most a 64 KiB body can carry) and `JSON.stringify` 5 000.

**Why:** older CPython raised `RecursionError` (not a `ValueError`) on deep nesting, which escaped
`except ValueError` handlers -- a classic hostile-body finding. It does not reproduce here.

**How to apply:** don't report "deep nesting crashes the parser" for a Python or Node endpoint in
this repo without re-measuring on the venv's own interpreter. iPad Safari (JavaScriptCore) was not
measured; a page served to the tablet is the one place it could still bite.
