---
name: reference_node_test_directory_arg_fails_use_glob
description: node --test <directory>/ raised "Cannot find module <directory>" instead of discovering .mjs test files, on Node v22.14.0 in this environment -- pass an explicit glob (shell-expanded to file args) or a filename instead.
metadata:
  type: reference
---

While adding `raster-chart-viewer/tests/js/drawing.test.mjs` for RC-2 (2026-12-08):
`node --test tests/js/` and `node --test ./tests/js/` both failed with
`Error: Cannot find module '<path>/tests/js'` (`MODULE_NOT_FOUND`), as if Node tried to `require()`
the directory itself rather than walk it for test files. Node version: v22.14.0.

**What works**: `node --test tests/js/*.test.mjs` (the shell expands the glob to explicit file
arguments before Node ever sees a directory path), or naming the file directly
(`node --test tests/js/drawing.test.mjs`). Both ran the suite correctly (23/23 passed).

Not investigated further (version/environment quirk, not a defect in the test file itself --
the same file runs fine once named explicitly). If a future task's instructions say
`node --test <dir>/` and it fails the same way, try the glob form before assuming the test file
itself is broken. Recorded in `raster-chart-viewer/CLAUDE.md`'s Commands section as the
documented invocation for that subproject.
