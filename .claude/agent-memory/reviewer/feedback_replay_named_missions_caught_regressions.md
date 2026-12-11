---
name: feedback-replay-named-missions-caught-regressions
description: Replaying the exact stored missions a review task names (not just reading the diff/implementation.md) caught two real player-facing regressions on mi-brief-comms-format round 4 that no unit test covered
metadata:
  type: feedback
---

On `feature/mi-brief-comms-format` round 4 (mission-interpreter, 2026-12-09), the orchestrator's
review task named three stored missions to replay (`~/dcs-petrobrain-mission-readings/`) and said
"report anything that reads wrong to a pilot." Doing the replay -- `build_pilot_brief_json` directly
against each stored `understanding.json`, read-only, not just trusting `implementation.md`'s own
reported replay output -- surfaced two real defects neither the implementer's own replay nor the
test suite caught:

1. A Mi-24 `<CLEAN>` (or any non-ATGM store) occupying **only** wingtip hardpoints (1 and/or 6, both
   outside `_MI24_EDITOR_TO_RACK`) renders as `"<item> (pylons )"` -- empty number set, dangling
   space, no number shown at all. The function's own docstring named the assumption this breaks
   ("presumed never to occupy a wingtip") -- but the existing test only ever paired a wingtip with a
   non-wingtip station, so the pure-wingtip case (an ordinary loadout shape, not a hypothetical) was
   never exercised.
2. The real CSAR mission's own comms line ("Middle Zone Controller ... - call sign Volga - 119.700
   MHz R-863 CHANNEL 9") has exactly one candidate segment between name and frequency, and that
   candidate is itself a callsign annotation, not a purpose. The new "classify by content, not
   position" splitter only folds a `"call sign <X>"` segment into the name when there is **more
   than one** candidate (the tested Rayak-Control 4-segment case); with one candidate, the
   "sole-candidate-is-purpose-verbatim" rule wins unconditionally, so the pilot's "What for" column
   shows "call sign Volga". This is a regression the new classifier introduced -- the old
   position-based parser would have fallen back safely on this exact line (frequency not at a fixed
   index), not mis-split it.

**Why this was easy to miss on a diff/implementation-notes read alone:** both implementer replays
(`implementation.md`'s own "Replayed against..." sections) happened to use missions/lines that
don't hit either edge case -- the implementer's own worked examples are real but not exhaustive
over every stored reading. The task's own instruction to replay the *named* missions (not whichever
ones the implementation notes already show) is what surfaced them.

**How to apply:** when a review task names specific stored missions/readings to replay, replay all
of them directly yourself (not just read the implementer's own replay output in `implementation.md`)
-- especially for aircraft-specific numbering/classification logic, where the edge case is "all
inputs land in the branch nobody tested" rather than a wrong formula. Treat "N candidates, pick by
count" branching (as opposed to "classify by content") as a smell worth checking at every count, not
just the tested one.
