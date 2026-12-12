# Pilot (rear) seat cockpit mask — plan

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the cockpit view below is a simulated Mi-24P cockpit.

Main-loop plan, 2026-12-12. Follow-up to `[[BL-B123]]`, which shipped `_PILOT_MASK` as a marked
placeholder (a copy of the front seat's mask) pending this measurement. No goal check or Plan
Aligner pass: the behaviour (Petrovich in the rear seat sees through the rear seat's window) was
settled and aligned under BL-B123; this is the measurement it waited for, plus the one mechanism
the measurement needs. Implementation offloaded to OpenCode as a trial (user, 2026-12-12: *"plan
it. This a is a good opportunity to test opencode handoff."*).

## The measurement (user, 2026-12-12, verbatim)

> *"pilot seat mask: horizontally symmetrical polygon: I'm giving the LEFT side points here.
> Inside of the polygon is window, pilot can see outside. Points (degrees azimuth left from
> boresight, degrees up(+) or down(-) from boresight).*
> *0, -7 / 22, -12 / 31, -24 / 100, -11 / 90, +7 / 68, +24 / 0, +65"*

Drawn to scale and confirmed with the user: https://claude.ai/artifact/CN13V5FZiFQ7rUWTprsrLH.
Four reference screenshots from the rear seat agree with it (a padded roof cuts the view from
above; the front cockpit blocks the view ahead and down).

Read as two edges over `abs(azimuth)`:

| abs azimuth | bottom edge (max depression, deg below boresight) | top edge (max elevation, deg above boresight) |
|---|---|---|
| 0 | 7 | 65 |
| 22 | 12 | — |
| 31 | 24 | — |
| 68 | — | 24 |
| 90 | — | 7 |
| 100 | 11 | −11 |

Rear cutoff 100°: nothing visible at or beyond it (the two edges meet there).

## The one mechanism change

`OcclusionMask` models only a bottom edge plus a rear cutoff; the module docstring says upward
visibility is *"deliberately not modelled... nothing this project cares about flies above a
helicopter at low level, and the rotor/roof would make a modelled upper limit fiction"*
(`plans/cockpit-visibility/plan.md` D2). **This measurement reverses that for the rear seat**: the
roof edge drops to +7° at 90° and below the horizon (−11°) at 100°, so between ~90° and 100° it
hides *ground* targets, not just aircraft. Without a top edge he would see through the roof there.

- `OcclusionMask` gains an optional top edge, `top_breakpoints`, default `None` = no top limit.
  The front seat keeps `None`: no top edge until the user measures one (user, 2026-12-12).
- `is_visible` additionally requires `elevation_deg <= max_elevation_deg(abs_az)` when a top edge
  exists. Every consumer (`visibility.check_visibility`, `contacts._callout_may_speak`,
  `attack_run._no_look_cause`, `body.py`'s expected-area evidence) goes through `is_visible`, so
  none needs touching (checked by grep at `a7dac80e`). `rear_cutoff_deg` readers
  (`eyesight_view`, `crew_console`'s report label) need nothing either.
- The scan plan reaches 9/3 o'clock (90°), inside the new 100° cutoff, so no sector is wasted.

## Stages (one commit each — mechanism and calibration never share a commit)

1. **Mechanism** — `top_breakpoints`, `max_elevation_deg`, the `is_visible` check, docstring
   paragraph rewritten, synthetic-mask tests. Front-seat behaviour byte-identical. Packet
   `handoff/1-P1.md` (tier C).
2. **Calibration** — `_PILOT_MASK` replaced with the table above, its comment rewritten as a
   measurement note, the "placeholder" wording removed from `cockpit_mask.py`. Packet
   `handoff/2-P1.md` (tier C).

Testable without DCS: both. Needs a flight: whether his rear-seat spotting now looks right — folds
into BL-B123's existing `#needs-flight` card (`docs/acceptance/2026-12-12-bl-b123-seats-card.md`).

## Consequence the user has been told

Straight ahead he sees only 7° down (front seat: 22°). At 500 m AGL a ground target under the nose
leaves his view inside ~4 km. Expected: he sits high and behind the front cockpit.
