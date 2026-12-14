# BL-19 Set Mark — explore notes

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions, nothing here touches real hardware.

Roadmap entry: `body-layer/ROADMAP/BL-19.md` (its "Settled in BL-17's explore" section still holds:
numbered, append-only, on the ground, offset taken at PTT release, spoken number only).

## 2026-12-11: start, priorities and command wording (user, verbatim)

> *"Start BL-19.*
> *Priorities:*
> *- mark current (own ship) location*
> *- mark relative from another mark*
> *- mark by snail coordinate.*
>
> *Style of commands:*
> *- "mark current position"*
> *- "set mark from <mark N>|<waypoint N> bearing <value>, <distance> km|m"*
> *- "set mark snail <grid alpha><grid aplha> <number> dash <number> dash <number>..." e.g. "set
>   mark snail Charlie Uniform 5 dash 1 dash 6""*

Found before asking: "mark here" already exists (legacy matcher, `mission_memory/marks.py`
`mark_here`, readback "mark N set"); `dcs_coords.snail` converts both ways; a two-letter MGRS 100 km
square does not repeat inside one DCS theatre (column letters cycle per 3 zones, row letters every
2000 km), so the zone can come from the theatre — to verify per theatre in the plan; waypoints need
`[[BL-B143]]` (deferred).

## Answers (user, 2026-12-11, verbatim)

> *"Readback: "mark <N>" only or "unable, <why>"*
> *2 - F10 map or more likely the raster chart viewer in Petrobrain.*
> *3 - Center point.*
> *4 - later*
> *5 - yes"*

So:

- **Readback** is `"mark <N>"`, or `"unable, <why>"`. No echo of the numbers, no snail readback,
  no landmark. (The roadmap's open MGRS-readback questions are answered by this: none for now.)
- **Bearing is measured off a map**: the F10 map, or more likely the raster chart viewer. The
  viewer's compass rose is aligned by the player to a *grid line* (`raster-chart-viewer/static/
  rose.js`, "lines up with a grid line"), so a bearing taken there is **grid north** of the MGRS
  grid — not magnetic, and not strictly true. See open question G1.
- **A snail mark is its cell's centre point**, whatever the depth. No area kept.
- **Waypoint origin: later.** `[[BL-B143]]` stays deferred; "from waypoint N" answers
  `"unable, <why>"` until then.
- **Old wordings stay**: "mark here" (and its two variants) and "mark target" keep working
  alongside "mark current position".

## Related: one pattern per rule (user, 2026-12-11, verbatim)

> *"Rules now limit one speech pattern sentence per rule. That may be a problem, it would be easier
> if there could be multiple patterns for one rule or multiple rules with similar patterns. This
> mark commanding is a good example why."*

The mark case: "mark here" / "mark this position" / "remember this location" / "mark current
position" are four wordings of one action. Today's grammar has optional groups and word-set
*slots*, but no literal alternation and no list of patterns per rule, so four wordings mean four
rules with copied handlers. See open question G2.

## Settled after the answers

- **G1 — grid north.** Proposed: a bearing from a mark is laid on the MGRS grid (mark → UTM
  easting/northing, add the offset, back), so it lands where the chart viewer's rose and ruler
  say. The user moved on without objecting (next message, 2026-12-11) — treated as accepted,
  not as an explicit yes; restate it in the plan's user decisions. Still unverified: which north
  the F10 map's ruler uses.
- **G2 — multiple patterns per rule** (user, 2026-12-11, verbatim): *"multi-pattern as part of
  BL-17, but do it now. Then continue with BL-19."* So it is a `[[BL-17]]` stage, built and
  merged on its own branch before BL-19's plan is built on it. Shape proposed:
  `when.speech(id, { "pattern 1", "pattern 2", ... }, category, handler)`; the clash check stays
  between rules, not between one rule's own patterns.
