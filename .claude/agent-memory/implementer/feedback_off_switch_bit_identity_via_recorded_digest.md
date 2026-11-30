---
name: off-switch-bit-identity-via-recorded-digest
description: BL-16 flight law -- prove "off value restores today's law bit for bit" by a sha256 digest of a rich toy-plant scenario recorded against the PRE-ITEM commit (git show to scratch), run on the hand profile, plus a sensitivity check that each switch ON changes the digest
metadata:
  type: feedback
---

When a plan says "constant X = off restores today's behaviour bit for bit", comparing the new
law against itself proves nothing. What worked (sortie 12 design batch, 2026-12-01, five items):

1. `git show <pre-item-sha>:aircraft-layer/dcs-export/Petrobrain/flight_control.lua > scratch`.
2. Run one rich driver (speed up/down, climb, descent, heading change; terrain if the item is
   terrain) printing the law's state at `%.17g` every few steps, against BOTH sources, on the
   test file's hand `_PROFILE` (where every batch term sits at its off value). Hash the output
   (sha256) and embed the pre-item digest as a literal, with the sha named in a comment.
3. **Sensitivity is the half people skip:** in the same test, assert that turning each switch on
   changes the digest. The first scenario I wrote exercised neither the stick-trim clamp nor the
   oppose guard (pitch errors never passed 3 deg at a fast plant pitch gain) -- the digest matched
   for the wrong reason. Slowing the plant's pitch response (q_gain 40 -> 12) fixed it.

**Why the hand profile:** later items keep shipping behaviour changes with the shipped profile, so
a digest recorded on it breaks at the next stage. The hand profile carries every later item at its
off value too, so each item's digest survived the remaining stages untouched.

**Bit-identity in code needs care:** write the new term so the off value takes literally the old
expression (e.g. `if k_up == k_down then <old rate form>`), and add terms only when nonzero
(`if rate ~= 0.0 then d = d + rate end`) -- `k*a - k*b` is not `k*(a-b)` in floating point.

Related: [[bl16-two-hand-profile-fixtures-mirror-new-fields]], [[bl16-bit-exact-take-pattern]].
