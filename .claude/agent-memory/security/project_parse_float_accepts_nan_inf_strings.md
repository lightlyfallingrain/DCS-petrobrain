---
name: project-parse-float-accepts-nan-inf-strings
description: Python's float(str) accepts "nan"/"inf"/"-inf" without raising ValueError -- a string-parsing sibling of the project's known json.loads NaN/Infinity finding, found in body-layer's ai_pilot_wheel._parse_float (not crash-capable there, not filed).
metadata:
  type: project
---

Python's `float("nan")`, `float("inf")`, `float("-inf")` all succeed (no `ValueError`), unlike
most other malformed strings. Any `try: return float(value) except ValueError: return None`
helper parsing a string from a LAN-facing mirror therefore does **not** catch a non-finite value
the way it looks like it should -- the same hazard this project's existing recurring-finding
memory documents for `json.loads`-sourced floats
(`.claude/agent-memory/dod/project_recurring_unguarded_nonfinite_float_before_conversion.md`),
but via `float(str)` instead of JSON number parsing.

Found in `body-layer/src/belief/ai_pilot_wheel.py`'s `_parse_float` (parses `apw_course_text`/
`apw_alt_text`/`apw_speed_text` from `Export.lua`'s AI-wheel overlay text, relayed over the
aircraft-layer LAN API), reviewed during the BL-16 2026-11-28 batch security pass
(`plans/flight-lift-vector/security-batch-2026-11-28.md`). Traced the one consumer that exists
today (`ai_pilot_wheel.nearest_speed_step`/`step_speed`): a `NaN` value does not crash (`value >
AI_PILOT_SPEED_STEPS_KMH[-1]` is `False` for NaN, and `min(..., key=lambda step: abs(step -
value))` with an all-`NaN`-comparison key deterministically keeps the first candidate rather
than raising) -- a **silent wrong-step** outcome, not a crash, and the whole poll is already
isolated by `body.py`'s own poll-cycle-wide `except Exception`. **Not filed as a backlog item**:
pre-existing (not introduced or newly reachable by the batch that found it), not crash-capable on
any current call site, same pattern on every other `_parse_float` caller (`apw_course_text`/
`apw_alt_text`) unchanged by that batch.

**Re-check this if**: a future change adds an `int()`/division/index operation downstream of
`_parse_float`'s (or `_parse_held_speed`'s) output without first checking `math.isfinite` --
that would make a non-finite string crash-capable the same way the now-fixed
`flight_authority.decide_carried_value_speech` finding was, and would warrant a Required Fix at
that point, not before.

See also [[project-recurring-unguarded-nonfinite-float]] (the `dod` role's memory on the
`json.loads` sibling of this same hazard class).
