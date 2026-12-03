---
name: scripted-edits-verify-anchors-first
description: A multi-substitution edit script that fails halfway leaves a half-applied file; check every anchor before writing any, and commit WIP before undoing -- never git checkout a dirty path (hook objects, 2026-12-03)
metadata:
  type: feedback
---

A script of several exact substitutions applied the first, then failed its second anchor. I undid it
with `git checkout <file>` on an uncommitted path, which the retro-2026-11-13 hook is there to stop.
Nothing was lost (the only change in the file was the script's own), but that was luck of scope.

**Why:** the check "the file holds nothing else" was in my head, not bound to the action.

**How to apply:** assert all anchors for all files first, then write. If a file must be reverted,
commit WIP first, or reverse the substitution in the script.
