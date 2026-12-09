---
name: project_rc3_direct_commits_skip_docs
description: RC-3's batch of four same-day commits (C6 removal 7a096c8a, U26 default cafea656, U27 config file 3d4b09d2/d189b675, numbers 452917fe) were authored directly (user + Claude co-author) outside the usual Architect/Implementer pipeline, and none updated implementation.md; the sibling wheel-pan commit (c9d5a001), same author, same day, did. CLAUDE.md's Structure/Testing file listing also silently missed the new static/wheel-pan.js module. Both backfilled at review-4.md.
metadata:
  type: project
---

Reviewing `f15592fa..452917fe` (`plans/rc3-chart-measuring/review-4.md`), five changes landed in
one batch: C6's handle-radius floor removed, U26 (default 10 km ruler), a Mac-touchpad wheel-pan
fix, U27 (`tools-config.json`), and km numbers at major ticks. Four of the five commits
(everything except wheel-pan) were authored directly — `Author: Simon Götz`,
`Co-Authored-By: Claude Opus 5.5` — rather than through an Implementer agent pass, and **none of
them touched `plans/rc3-chart-measuring/implementation.md`** at all. The wheel-pan commit, same
author, same day, *did* add its own "Fourth pass" section. These are real, player-facing behaviour
changes (not the "testing aids take the light path" exemption — root `CLAUDE.md` scopes that to
debug/calibration helpers, not shipped ruler behaviour), so `implementation.md` silently stopped
being the record of what shipped, for exactly the commits that most needed it (a default value
change, a new config-file contract, a new drawn element).

Separately, the same batch added a whole new two-layer (pure-core/DOM-wiring) module,
`static/wheel-pan.js`, with its own `tests/js/wheel-pan.test.mjs` — but
`raster-chart-viewer/CLAUDE.md`'s "Testing" exception bullet and its `static/`/`tests/` file
listings under "Structure" (which name `drawing.js`, `chart-tools.js` and `ruler.js` individually,
by design — this project documents every module following the pattern) never gained an entry for
it, even though a sibling commit that same day *did* update `CLAUDE.md` for U27.

**Why this matters for review:** a feature built through a mix of full agent passes and quick
direct commits does not reliably get the same documentation discipline on every commit, even from
the same author on the same day. Checking "does implementation.md cover this batch" and "does
CLAUDE.md's file listing name every new file" cannot be inferred from whether *some* commits in
the batch did it right — each commit needs its own check.

**How to apply:** when a review's commit range mixes commits with different authorship patterns
(agent-attributed vs. direct user+Claude), check each commit's own diff for whether
`implementation.md` and the subproject's `CLAUDE.md` file listing were touched, not just whether
the batch as a whole "has an implementation.md section somewhere" or "CLAUDE.md was edited at all"
— both were true for this batch and both were still incomplete. Backfilled as a new "Fifth pass"
section in `implementation.md` (marked Reviewer-authored, from the commits) and as direct edits to
`CLAUDE.md`'s two listings, both as required fixes in `review-4.md`.

See [[feedback_architecture_decision_text_vs_scoped_down_build]] for the adjacent but distinct
pattern (a plan document not reflecting a build-time scope-down) and
[[project_rc3_ruler_edge_line_not_exposed]] for a third variant on this same plan (a plan's
forward-looking requirement, not a deferral, going unchecked).
