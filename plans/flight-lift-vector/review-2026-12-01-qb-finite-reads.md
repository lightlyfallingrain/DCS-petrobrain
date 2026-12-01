# Review — Q-b, finite checks on the estimator's raw reads (2026-12-01)

Petrobrain is a hobby add-on for the DCS World video game; everything here is the simulated
Mi-24P in that game.

- **Commit reviewed:** `ae7272d2` ("Finite checks on the estimator's raw reads, Q-b"), parent
  `b370c12d`, branch `feature/bl16-lift-vector-law`.
- **Request:** `review-2026-12-01-u42-u44.md`, design question Q-b.
- **Implementer's account:** `implementation-s14-design-pass.md`, "Pre-DoD fix: finite estimator
  reads (Q-b)".
- **Rule served:** root `CLAUDE.md`, "Sane values, always".

### Review Summary

`read_estimator_raw` now uses `law_is_finite` everywhere it used a type check: position (all
three), heading, pitch, bank, the three angular rates, the slip ball, and the vector velocity
(all three or none). A non-finite value takes the path a missing value already took. The change
is mechanical and matches what Q-b asked for. It answers the recommendation in full.

**Finite reads behave exactly as before.** For a finite number, `law_is_finite(v)` and
`type(v) == "number"` give the same answer. Each changed line keeps its old assignment, so a
finite value produces the same output. The ball's old check also tested `v == v`, and that is
the same for finite values. The vector change differs from the old code in one case only: one or
two components readable and the rest missing or non-finite. In that case the old code always
raised (see departure 1 below), so no case that used to run without error behaves differently
now. Sortie 15 flew the law without this commit, and nothing it saw changes.

**Mechanical checks** (from `aircraft-layer/`, at `ae7272d2`):

| check | result |
|---|---|
| `ruff format --check src tests` | pass |
| `ruff check src tests` | pass |
| `mypy src` | pass |
| `luac5.1 -p dcs-export/Petrobrain/flight_control.lua` | pass |
| main-chunk locals, `luac5.1 -l -l`, old → new | 169 → 169 |
| `GETGLOBAL` names, old vs new | identical, 39 names |
| all six `tests/test_flight_control_*` files | 687 passed, 1 xfailed |

**Departure 1: the vector is guarded all-or-none, not per component. I agree.** `est_sample`
uses the vector whenever `raw.vec_n ~= nil` (`:5294`, `:5339`, `:5347`), and then pushes
`vec_u`/`vec_e` into `est_ring_push`. There `ring.sum_v + value` raises on nil. `est_ring_rebase`
recomputes `sum_t`/`sum_t2`/`sum_tv` but not `sum_v`, so a NaN or an inf pushed into a ring
stays in `sum_v` until the estimator resets. Once the inf ages out, the sum becomes `inf - inf`,
which is NaN. I ran the brief's literal per-component guard (`law_is_finite` on each component
separately) as a mutant against the new test:
- `vec_y` or `vec_z` bad: every case **raises in the harness** (`attempt to perform arithmetic on
  local 'value' (a nil value)`), so the test is red.
- `vec_x` bad: the case survives. It is equivalent, because a nil `vec_n` already skips the whole
  vector.

So the departure fixes a real defect in the literal brief, and the test catches it.

**Departure 2: the trace-only reads are left unguarded. I agree.** `accel_units_*`, `aoa`,
`aoss`, and the six RPM args are read only at `:5215–5226`, each through `tostring` into the
trace line. Nothing else reads them, and they close no loop. A NaN there is information in a
log. Guarding them would hide it and protect nothing.

**Per-guard mutation, done independently.** I reverted each of the 13 guards to its old type
check, one at a time, against patched text and never against the working file. Each mutant ran
under NaN, +inf and −inf, with unique needles asserted.

- **38 of 39 mutants are red.** The one green mutant is the ball under NaN, which is correct: the
  old check already caught NaN.
- **The implementer's finding reproduces exactly.** With the `ang.x` guard reverted, ±inf leaves
  the take `active` with a swing of 0.999 / 1.001: the roll stick is hard over and the output hold
  never sees it.
- **Not in the implementer's account:** with the `ang.z` or ball guard reverted, ±inf also
  swings an axis by 0.68–1.15 before the release (`swing` 0.855/1.145 for `ang.z`, 0.960/0.681
  for the ball). Those reads were briefly finite-but-hard-over too, before the NaN arrived. The
  swing assertion catches them as well, so this adds weight to the fix and needs no action.

The test's three assertions each do real work:
- `fc_mode == "active"` catches the U44 release.
- `swing < 0.1` catches a clamped hard-over.
- `moved > 0.1` catches an axis that stays frozen.

### Required Fixes

None.

### Optional Refinements

Four of these answer the brief's question: can anything else downstream of the estimator still
put a stick hard over? With the raw reads finite, **no non-finite value reaches the estimator's
outputs from these reads.** Four paths remain that could still produce a large but finite value.
None of them is Q-b's, and none blocks DoD.

1. **`est_euler_rates` uses `tan_theta` without the guard that `psi_dot` has** (`:4900–4906`).
   `psi_dot` is computed only when `|cos θ| > 1e-3`. `phi_dot` multiplies by `tan θ` with no such
   check. A finite pitch read within about 0.06° of ±90° gives `tan θ > 1000`, which makes
   `phi_dot` large but finite. `measured.phi_dot_deg_s` (`:5937`) carries it into the law, where a
   clamp can turn it into the same hard-over the inf case gave. Near-vertical pitch is far outside
   the Mi-24P's envelope, and `check_envelope` has no pitch release. This existed before Q-b.
   **Suggest a backlog item:** apply the same `cos θ` floor to `phi_dot`, or saturate it at a
   plausible roll rate.
2. **`math.deg` can overflow a finite read.** A finite raw read above about 3e306 rad (or rad/s)
   becomes ±inf after `math.deg`. This is theoretical, since no DCS read is anywhere near that
   size. It is the first-order version of item 3.
3. **`law_is_finite` does not bound magnitude.** A finite but implausible read, such as a roll
   rate of 10 000 °/s, still passes and still clamps to a hard-over stick. Fully meeting "sane
   values, always" would need a plausibility bound on each read. This is a design question, not a
   mechanical fix. Any bound has to stay loose enough not to hide a real departure: the
   2026-11-23 trace shows `phidot` reaching 536 °/s while the aircraft was genuinely departing.
   Worth one line in the BL-16 backlog, not more now.
4. **Outside the estimator, a few take-time reads are still checked for type only.** They are
   `flight_desired.lua`'s `reseed_from_measured` (heading, AGL, IAS), `get_take_speed_kmh` (IAS,
   `:6714`), `snapshot_takeover_mode` (bank, `:4416`) and the status line's `measured_heading`.
   Things I did not trace:
   - **Whether any of them reaches an axis.** The law's own take reads `measured` (guarded) and
     `seed.*`. The reseed stamps itself as applied.
   - **What `get_take_speed_kmh` returns for a ±inf IAS.** It would be inf, or NaN at λ = 0. That
     value goes into `desired.ias_kmh`, and I did not trace where it goes from there.

   Recorded so that DoD or Security can decide whether it is worth a look. It is not a finding.

### Comment fix made by this review

The docstring of `test_the_pitch_axis_answers_again_after_a_nan_pitch_read` said "0.8 s, not 1 s:
the estimator's own pitch read has no finite check". That has not been true since this commit.
I rewrote the sentence in the past tense ("when written, … had no finite check"), noted that Q-b
added the check and kept the 0.8 s window, and pointed to the new test. This changes the comment
only. The file passes `ruff`, and the review test file passes in full (76 passed).

### Notes

- **The plan-decision ledger does not apply.** This is a single pre-DoD fix that answers one
  review question (Q-b), not a plan stage with `U<n>` items. I checked it against Q-b's text by
  hand.
- **No new tunable constant, no vocabulary change.** No `defaults.toml` is involved, since
  aircraft-layer has no loader.
- **The implementer's memory file is accurate:** the NaN and inf paths differ, and the getter
  mocks are shared. It is staged in the commit.
- **The harness runs on `luajit`** (`/opt/homebrew/bin/luajit`), not on 5.1. The 5.1 constraints
  above were checked separately with `luac5.1`.

### Verdict

APPROVED

### Review Confidence

Full read of the diff, of `read_estimator_raw`, `est_sample`, the ring push/rebase,
`est_euler_rates`, `read_measured`, `check_envelope` and `write_outputs`' hold logic. Mutation:
every guard, under each of the three bad values, plus the brief's literal per-component vector
guard. The downstream survey (Optional items 1–4) is by reading, not by running.
