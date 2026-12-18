---
name: feedback_new_voice_path_honours_confirm_floor
description: A new route from a voice clip to an action must honour CONFIRM_FLOOR like classify_response and _open_repair do -- BL-B174's brain pick acted on clips an exact match would have refused
type: feedback
---

BL-B174's step-4 pick (2026-12-18) started for any unplaced clip; an exact command heard below
`CONFIRM_FLOOR` (0.30) gets "say again" from `classify_response`, and `_open_repair` refuses below
it too, so the garble path was the one route that acted on a clip that faint. Caught at review
(self-review), fixed before merge.

**Why:** every voice route that ends in an act sits behind the same STT-confidence floor; a new
route that skips it is inconsistent in the direction the user would least expect (a worse clip
acts where a better one is refused).

**How to apply:** when a change adds a voice route to `handle_command`/`_open_repair`, grep
`CONFIRM_FLOOR` in `crew_console.py` and check the new route against it. Related:
[[project_unaddressed_voice_miss_never_calls_brain]].
