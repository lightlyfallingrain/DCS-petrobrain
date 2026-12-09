---
name: second-renderer-same-narrative-field
description: a cleaning fix applied to one renderer of a narrative field (LAN page) left a second renderer (console text) reading the same raw field untouched -- caught only by replaying the named real mission through both functions, not by the diff or the test suite
metadata:
  type: feedback
---

Round 8 of `mi-brief-comms-format` (`pilot_brief_page.py`, 2026-12-09): `f9bb967f` added
`_strip_epistemic_tag` and applied it to `mission_summary`, `threat`, and every narrative list
item consumed by `build_pilot_brief_json` (the LAN brief page). `service/briefing_text.py`'s
`render_pilot_briefing` (the console brief, actively used by the MI service's console output)
reads `narrative.get("mission_summary")`, `narrative.get("support")`, `narrative.get("threat")`,
`narrative.get("friendly_operations")` from the exact same stored `narrative` dict -- same keys,
same raw strings -- with no import of the stripping helper. `ruff`/`mypy`/the full pytest suite
(393 passed) were all clean; nothing in either failed. The task prompt explicitly named this risk
("nothing else ... shows the tag and should strip it too") and the only thing that actually
proved it live was replaying the real mission named in the feedback doc
(`8180dad1d565…`, "EVACUATION") through `render_pilot_briefing` directly -- it printed
`Mission: INFERENCE: Shilov's Mi-24P crew escorts...` verbatim, the identical defect the commit
was written to fix on the other path.

**How to apply**: whenever a fix cleans a value pulled from a shared upstream dict/field (here,
`narrative`), grep for every other reader of that same dict key before approving -- not just the
one file the diff touched. Two renderers of the same narrative/fact field is a recurring shape in
this codebase (`pilot_brief_page.py` for the LAN page, `briefing_text.py` for console,
`loadout_display_items` shared between them deliberately). A shared cleaning helper belongs one
level below both readers (e.g. `schema.tags`, which already owns `EpistemicStatus`), not private
to whichever file happened to get the bug report first. See
[[feedback_replay_named_missions_caught_regressions]] for the sibling lesson (replay the named
mission, not just the unit test, to catch what a diff-only read misses) -- this is the same
method applied one hop further: replay *every* function that reads the field, not only the one
the diff changed.
