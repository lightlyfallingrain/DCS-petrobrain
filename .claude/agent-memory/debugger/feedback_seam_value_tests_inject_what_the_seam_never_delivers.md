---
name: seam-value-tests-inject-what-the-seam-never-delivers
description: BL-B154 card 12 (2026-12-11) -- flight_control.lua passed an unseeded learnt value (fc_pedal_ceiling, nil until the pedal pins) to the one law while every test and the toy injected 0.678; when a law field is None on every trace row, read the seam line and the module-local's initial value before the law
metadata:
  type: feedback
---

When a one-law input is `None` on every row of a flight trace, check first what the seam in
`flight_control.lua` puts into `measured` for it and what the module-local starts as, before
reading the law.

**Why:** card 12's descent (220 m at 2.5 m/s, collective frozen) came from
`measured.pedal_ceiling_positive = fc_pedal_ceiling.positive` with `fc_pedal_ceiling = {}`: a
learnt value that stays nil in any flight that never pins the pedal. A comment beside the seam
said "never nil". Today's law adds the seed itself; the one law did not. Every direct test passed
0.678 and the toy set it every step, so the normal in-flight state was never exercised. The only
"missing" test ran 2 s and asserted the faulty behaviour as correct.

**How to apply:**
- A lazily seeded module-local (`x or profile.seed` at its readers) is nil at any new reader.
  Grep the readers and compare.
- A "missing means no room" rule copied from an aircraft-limit line onto a learnt estimate makes
  the unlearnt state a standing limit. Ask whether "missing" is a fault or the normal start.
- Look for one missing value read two opposite ways by a limit and by the limit's own way out
  (here: pedal line "no pedal", speed-up trigger "pedal fine"). That pair has no exit.
- A bounded raise with the demand always upward shows as an exactly constant output. Count
  unique values and the sign of the demand before suspecting a hold or a stuck write.
- `out_pedals` includes the write bias (0.33 here); the law-domain pedal is `ck_y` / arg 1103.

Related: [[project_flight_control_pmeas_is_law_domain]]
