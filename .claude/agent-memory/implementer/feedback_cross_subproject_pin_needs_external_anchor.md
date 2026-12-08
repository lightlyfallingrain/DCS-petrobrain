---
name: cross-subproject-pin-needs-external-anchor
description: when two independent subprojects each hand-copy a value from the other (module independence), a "pinning test" that compares one side's copy against a hand-typed literal in the SAME test file is not a drift guard -- it must assert each side's own real implementation against one externally-fixed anchor, copied verbatim into both test files
type: feedback
---

Found on MI-7 (`plans/mi-briefing-reading/review-stages1-4.md`, required fix 1). A module
(`mission-interpreter/src/filter/type_prior.py`) hand-copies a lookup table from another
subproject's real implementation (`body-layer`'s `perception.object_model.profile_for`) because
module independence forbids importing it. The "pinning test" asserted the copy against a
hand-typed `expected` dict living in the *same test file* -- both "sides" of that comparison were
maintained by the same hand, so a real drift in either table could never fail it. It read like a
regression guard and was not one.

**The fix, and the only shape that actually works**: find (or make) one value computed
*externally* to both implementations -- here, by literally running `profile_for` against every
row once and writing down the result -- and have **both** subprojects' own tests assert their own
real implementation against that same literal, copied verbatim into both test files. Neither
subproject imports the other's code or test. A drift in subproject A's implementation now fails
A's own test (it no longer matches the anchor); a drift in B's implementation fails B's own test
the same way.

**Why**: `mission-interpreter/src/miz/mission_key.py` already has exactly this shape for a
different value (a SHA-256 hash both the MI service and the aircraft-layer collector compute
independently from the same fixture bytes, pinned as one committed hex constant in both sides'
test files) -- it is the project's own established precedent, named by the review as "the
precedent it claims to follow" and initially *not actually followed*. When asked to fix a
copied-table drift guard, look for this exact shape first rather than inventing a new one.

**How to apply**: whenever one subproject hand-copies a lookup/mapping from another's real code
(module independence boundary) and needs a "this must stay in sync" test, the anchor is a tuple/
dict literal computed once (by actually running the source implementation), duplicated byte-for-
byte in both test files, with a comment in each pointing at its twin. Never let one side's test
import or re-derive the anchor from the other side's code, and never let the "expected" value be
hand-typed fresh in the same file as the thing it's checking -- that collapses back to a self-pin.

See [[feedback_a_literal_pin_is_not_a_drift_guard]] (reviewer memory, same incident, the review
side) and `.claude/agent-memory/reviewer/feedback_equivalence_test_must_not_import_the_code_it_pins.md`.
