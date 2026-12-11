---
name: test-fixture-pattern-drift-from-real-lua
description: audio-adapter's hand-copied flight.lua pattern fixtures (test_flight_rules_matching.py) had already drifted from the real shipped rule file -- check with a real push, not just by reading both files side by side
metadata:
  type: project
---

`audio-adapter/tests/test_flight_rules_matching.py`'s `_FLIGHT_RULE_PATTERNS` is a hand-copied
mirror of `body-layer/config/rules/flight.lua` (module independence forbids importing the real
file). As of BL-17's multi-pattern stage (2026-12-11), two entries had silently drifted from the
real shipped grammar:

- fixture `level_flight` = `"level flight"` (plain literal); real rule = `"level <form:flight|off>"`
  (word-set — also accepts "level off").
- fixture `level_off` = `"level off"`; real rule = `"stop turn"`.

Found while adding "level off" as a second pattern to `level_off` for the plan's own U25 proof: the
*real* `check_rules.py` run correctly rejected it (collides with the real `level_flight`'s word-set
on "level off"), but the fixture's own drifted pair, pushed through `compile_rules` directly, shows
**zero collision** — because the fixture's `level_flight` never actually accepts "level off" in the
first place. The fixture's own module docstring already warns "keep in sync by hand," and this is
exactly the failure mode that warning exists for: it read as in-sync (both files mention "level
off" somewhere) while actually encoding a different grammar.

**Lesson**: when a fixture claims to mirror a real file by hand, a side-by-side read is not enough
— run the *real* file's rule through the real checker (`tools/check_rules.py`) before trusting a
hand-copied test fixture's own behaviour matches it, especially before adding or reasoning about a
collision case. Left unfixed (out of scope for the multi-pattern stage) — flagged in
`plans/speech-rules/implementation-multi-pattern.md`'s "Notable Discoveries" for whoever next
touches `flight.lua`'s `level_flight`/`level_off` rules.

See also [[feedback_grep_all_call_sites_not_just_plan_named_ones]].
