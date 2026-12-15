# AC-B24 — A non-finite collective rate passes `law_clamp` into `u_c`

- [ ] **AC-B24 — `law_clamp` lets a NaN through, so a non-finite `u_c_rate` reaches the collective state.**
  #status/open Filed 2026-12-03 (BL-B150 Stage 1 review, question 4; DCS World video game add-on).

  `law_clamp(v, lo, hi)` is two comparisons that are both false for NaN, so NaN comes back unchanged. The stick, pedal and
  Stage 1 terms guard their own rate reads (`law_is_finite`); `u_c` itself does not. Pre-existing, and not made worse by
  Stage 1. Root `CLAUDE.md`, "Sane values, always", calls a NaN passed downstream a defect "wherever it comes from". No
  flight symptom known; a fix means auditing every source of `u_c_rate`.

  **2026-12-15, BL-B154 Stage 8:** `law_clamp` stays as shared code (other callers still use it unguarded),
  but the specific case this item named — today's law's own `u_c_rate` reaching it unchecked — is gone
  with `law_update` (plan `plans/flight-law-one-law/plan.md` 1.28 (7)). The one law does not reuse
  `law_clamp` for its own collective rate: `flight_law_one.lua` defines its own `clamp`/`finite` pair and
  checks every value finite before clamping (its own file comment names this item explicitly, line ~63).
  Security's deep analysis over the whole BL-B154 branch (`plans/flight-law-one-law/review-security.md`)
  found no unguarded non-finite float reaching a write in the new law. This item now tracks only
  `law_clamp`'s remaining unguarded callers outside the one law, if any — re-check by grep before closing.
