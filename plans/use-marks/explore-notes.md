# BL-20 Use marks — explore notes

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions, nothing here touches real hardware.

## 2026-12-11: the ask (user, verbatim)

> *"Now that we have marks:*
> *- scan area around mark*
> *- fly to mark"*

Found before asking: sector scans are ownship-relative (ahead/left/right/full, o'clock, compass,
bearing); "look <where> [n km]" sends the 9K113 on two near-to-far sweeps at a spot (BL-B89
Stage 2); a `watch_contact` task revisits a contact; flight heading goals exist in both flying
modes (`flight.*` actions), and BL-B154 is reworking the mode-1 law on its own branch, so "fly to
mark" would only produce heading goals and leave the law alone.

## Questions asked, and the answers (user, 2026-12-11, verbatim)

Asked: 1 what an operator does when told to search around a point (circle? radius? spoken?);
2 mark behind or far away; 3 standing task or one pass; 4 what happens on reaching the mark;
5 does "fly to" change only heading; 6 both commands together?

> *"1 - set default radius to 1 km, make it configurable. Allow user to specify radius in scan
> command "scan mark <number> [radius <distance>]"*
> *2 - say "unable, beyond range"*
> *3 - more like "watched" behaviour. It gets attention immediately and is scanned until scan is
> complete. Then scan goes back to previous state AND that mark is wathced and scan return there
> periodically.*
> *4 - fly over. other behaviour TBD and later.*
> *5 - heading only.*
> *6 - possible, but as different commands."*

So:

- **"scan mark N [radius D]"** — a circle around mark N, radius 1 km by default (a tunable
  constant), or the spoken distance (BL-19's `distance` slot: "radius 2 kilometers", "radius
  5 0 0 meters").
- **Too far → "unable, beyond range".** Open: what "range" is (see Q-R below).
- **Like a watch:** the mark area gets his attention at once and is scanned until that scan is
  complete; then his scan returns to what it was before, **and** the mark stays watched — his scan
  comes back to it periodically.
- **"fly to mark N"** — steer to the mark and fly over it. Heading only: height and speed stay as
  they are. After the overflight: "TBD and later".
- **Separate commands**; flying to a mark and scanning it can both be running.

## Q-R answered (user, 2026-12-11, verbatim)

> *""beyond range" -> beyond 9K113 range or limits, beyond player bubble, hidden by terrain"*

Clarified the same day (user, verbatim): *"beyond the player bubble … -> beyound *Petrobrain*
player bubble."* … *"it should be 10 km radius from own ship. 9K113 has an exception to that.
that was set back when building scanning"*. In code: `perception.association.
PLAYER_BUBBLE_RADIUS_M` = 10 000 m from ownship, with `[[BL-B64]]` Stage 2's directional
exemption — the 9K113 sight's cone (`SightCone`) reaches out to the optic's own `range_cap_m`.
Reuse both; do not invent a second radius.

So "unable, beyond range" covers three cases: the mark area is beyond the 9K113's range or
outside its limits (gimbal/field — e.g. behind); it is beyond the player bubble; or it is hidden
by terrain. Note for the planner: terrain visibility must come from DCS's own line of sight (the
aircraft-layer LOS channel), not world-model LOS, which is testing-only (2026-10-05 direction,
`[[BL-11]]` Stage 4).
