---
name: mi8-implementer-claim-vs-real-profile-for
description: Implementer's own "Notable Discoveries" claim about a missing table entry's effect was wrong -- checked profile_for directly instead of trusting the log
type: feedback
---

MI-8 Stages 4-6 (`plans/mi-brief-prose/implementation.md`) claimed the real CSAR mission's
`ZSU-57-2` was missing from `mission-interpreter/src/filter/type_prior.py`'s `_TYPE_TO_OP_CLASS`,
"silently dropping 'self-propelled AAA' from the real mission's own threat line."

Checked by hand: `body-layer/src/perception/object_model.py::profile_for("ZSU-57-2")` resolves via
the `"zsu-57"` substring keyword to `OP_ARMORED`, not `OP_SPAAG` -- body-layer's own table does not
classify this unit as self-propelled AAA at all. The table's own stated invariant is "copy
`profile_for`'s real result, never invent one" (`type_prior.py`'s module docstring), so the correct
addition is `OP_ARMORED`, which folds into the "armor" phrase the mission's threat line already
shows (from `BMP-2`). **The gap is real (an unmapped type contributing nothing instead of its
correct bucket) but has zero visible effect on the rendered page either way** -- not the defect the
implementation log described.

**Why:** an implementation log's own characterization of a discovered gap's *consequence* is a
claim, not a fact -- it can be wrong about which bucket a real cross-subproject table would
actually resolve to, especially when that table lives in a sibling subproject the implementer
didn't re-check at the source. "The pilot would see X missing" needs the same "read the state, not
the account of it" treatment ([[feedback_verify_state_not_the_account_of_it]]) as any other claim --
check the actual `profile_for`/pinned-table result, don't trust the log's inference about what a
missing entry would have produced.

**How to apply:** when a review task hands you a specific real-world gap to judge (counts,
categories, any cross-subproject-pinned value), re-derive the correct value from the authoritative
source directly before accepting the log's framing of what it would change. A "real but invisible"
finding is a different verdict (optional note, not required fix) than "real and visibly wrong."
