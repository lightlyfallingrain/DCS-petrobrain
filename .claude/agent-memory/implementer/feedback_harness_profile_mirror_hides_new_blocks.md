---
name: feedback-harness-profile-mirror-hides-new-blocks
description: aircraft-layer whole-module Lua harness (test_flight_control_lua._PREAMBLE) has a hand-written flight_profile mirror -- a feature gated on a NEW profile block reads "off" there silently; and pin a write digest on the base BEFORE editing flight_control.lua
metadata:
  type: feedback
---

`tests/test_flight_control_lua.py`'s `_PREAMBLE` defines `flight_profile.ACTIVE` by hand. A new block
added to `flight_profile.lua` (BL-B154's `one_law`) is absent there, so code gated on it takes its
"off" path in every whole-module test, and a test of the "on" path fails for the wrong reason (it did:
the seam test read `rules` until the driver loaded the real block with
`flight_profile.ACTIVE.one_law = dofile(<profile>).PROFILES["Mi-24P"].one_law`).

**Why:** the silent "off" is also the bit-for-bit path, so a digest test passes whether or not the new
code ran — the negative-space trap.

**How to apply:** for "today's law unchanged", write the scenario driver first, run it on the
untouched file and pin that digest, then build; run the same digest with the new modules and the real
profile block loaded, and add one perturbation that must change it. The trace can be built without
`lfs` by patching `flight_trace_log(format_trace_line(` to `(function(line) end)(format_trace_line(`.
Related: [[feedback_off_switch_sensitivity_must_toggle_the_old_path]],
[[feedback_scratch_variant_of_the_law_not_the_working_file]].
