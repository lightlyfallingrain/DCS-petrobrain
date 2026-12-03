# AC-B24 — A non-finite collective rate passes `law_clamp` into `u_c`

- [ ] **AC-B24 — `law_clamp` lets a NaN through, so a non-finite `u_c_rate` reaches the collective state.**
  #status/open Filed 2026-12-03 (BL-B150 Stage 1 review, question 4; DCS World video game add-on).

  `law_clamp(v, lo, hi)` is two comparisons that are both false for NaN, so NaN comes back unchanged. The stick, pedal and
  Stage 1 terms guard their own rate reads (`law_is_finite`); `u_c` itself does not. Pre-existing, and not made worse by
  Stage 1. Root `CLAUDE.md`, "Sane values, always", calls a NaN passed downstream a defect "wherever it comes from". No
  flight symptom known; a fix means auditing every source of `u_c_rate`.
