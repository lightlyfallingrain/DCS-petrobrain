# 2026-12-08 — brief feedback: route place names, loadout counts (Ka-50 "Convoy Hunt")

DCS World video game add-on. Captured before any fix (capture-then-explore). Mission:
`win-mac-sync/from-windows/mission-files/ka50/Convoy Hunt.miz`, run through
`run-scripts/test-mission-interpreter.sh` from the root at `a57324b9`.

## Console brief as printed

```
Route:
  WP0 -> 70°, 5.8 km -> Ozurgeti
  Ozurgeti -> 163°, 8.8 km -> WP2
  WP2 -> 232°, 11.7 km -> Kobuleti
  Kobuleti -> 340°, 12.4 km -> WP4
  WP4 -> 70°, 5.8 km -> WP5
...
  Loadout:
    - APU-6 - 6 x 9M127 Vikhr - ATGM, LOSBR, Tandem HEAT/Frag (pylons 1, 4)
    - 40 x S-8OFP2 (pylons 2, 3)
    - <CLEAN> (pylons 5, 6)
```

## User's words (verbatim)

1. Route: *"this route seems weird, does it really have those location names in between?"*
2. Loadout: *"`APU-6 - 6 x 9M127 Vikhr - ATGM, LOSBR, Tandem HEAT/Frag` -> '6 x 9M127 Vikhr'. And I
   think here too it's 6 per pylon and since there's these on two pylons it's 12."*
   *"-> Rule take the amount of missiles/rockets/rounds per module and multiply it by how many
   modules are carried. This get's us the Mi-24 ATGM and rocket counts as well."*

## What the files say (checked, main loop)

- The `.miz` names none of those places. Editor names of the own route: WP0 airfield start
  (Kobuleti, airdromeId 24), WP1 "Nav Point 2", WP2 "Attack Point", WP3 "Egress Point",
  WP4 "Nav Point 5", WP5 "Landing" (Kobuleti).
- The labels are code-made: `schema.briefing_facts._place_name` → world-model
  `describe_position`'s `nearest_settlement` (OSM polygon). WP1 got "Ozurgeti" (OSM `town`,
  22.6 km², 108 m away) though the real town of Ozurgeti is ~20 km east-south-east; WP3 got
  "Kobuleti" (`town`, 39 km², 1.7 km) 13 km south of the airfield. WP0/WP5, sitting on Kobuleti
  airfield (`nearest_airfield` 242 m), got no name at all.
- Loadout: `total_round_count` halves the pylon count for any ATGM it reads as "paired" (the
  Mi-24P Shturm/Ataka rack), so the Ka-50's two APU-6 (pylons 1, 4) came out as 6, not 12; the
  short-name table has no entry for the Ka-50's Vikhr launcher, so its long DCS name printed.

## Decisions (user, 2026-12-08, verbatim)

Waypoint names:

> *"- always WP<N>*
> *- append apt/settlement name if waypoint is inside it or within a few hundred metres"*

Mi-24P count, on the main loop's reading *"DCS spreads one Mi-24P launcher over two pylon numbers,
so that mission has 2 launchers × 2 = 4"*: *"correct"*.

So the rule is per-launcher count × launchers carried, where a launcher is the physical module:
one per pylon, except the Mi-24P's paired ATGM rack (two pylon numbers per launcher). The Ka-50's
APU-6 is one launcher per pylon: 6 × 2 = 12.

"A few hundred metres" is taken as **400 m** (main-loop first cut, a named constant).

## Correction (user, 2026-12-08, with a screenshot of the Mi-24P's right wing)

> *"let me explain with image. Here's [right] wing of the Mi-24 and it's hardpoints.*
> *inboard rocket pod S-8 / middle pair of ATGM tubes / outboard pair of ATGM tubes / ATGM's come in
> pairs"*

So the earlier "2 launchers × 2 = 4" reading (and its "correct") is withdrawn: each DCS pylon number
is one hardpoint (right wing: 4 inboard rocket pod, 5 middle ATGM pair, 6 outboard ATGM pair;
mirrored 3/2/1 on the left). "2 x 9M114 Shturm" on pylons 1, 2, 5, 6 is 4 pair-launchers = **8
missiles**. The rule is uniform with no special case: per-launcher count × pylons carrying it.

## Clarification (user, 2026-12-08) — supersedes the "Correction" section above

> *"In Mi-24 ATGM pylons and helicpter *hardpoints* are different.*
> *One ATGM launcer attaches to *one* hardpoint, but it has *two* missiles and maps to *two* pylons.*
> *Therefore, ATGM loaded on outer hardpoint on both wings, is 2 missile tubes (=2 pylons) on either
> side = 4 missiles (=4 pylons).*
> *ATGMs on outer and middle hardpoints become 8 missiles and 8 pylons, though they take 4
> hardpoints.*
> *S8 rocket pod takes 1 hardpoint and has 20 rockets. Carrying one on both inner pylons gives 40
> rockets. Carrying 4 pods gives 80 rockets.*
> *For Ka-50, the Vikhr pod carries 6 missiles per hardpoint, but then Ka-50 has not separate pylon
> concept like the Mi-24 does."*

So: the "8 missiles" correction above is **withdrawn**; the CSAR mission's "2 x 9M114 Shturm" on
pylons 1, 2, 5, 6 is **4 missiles** (2 launchers, 4 pylons). The original halving was right for the
Mi-24P ATGM launcher (one DCS pylon per missile tube, two per launcher). The bug is only that it
was applied to the Ka-50's Vikhr pod, where pylon = hardpoint: 6 × 2 = **12**. Rocket pods: one
pod per pylon, 20 each.

## Hardpoints, pylons, stations (user, 2026-12-08, late) — supersedes both sections above on counts

The user sent two guide pages (mission-editor loadout table; cockpit missile-station selector) and
the guide's text: *"Weapon Station (Pylon) numbering is different from the Missile Station
numbering … Missile stations are numbered from 1 to 8. The numbering order from left to right is
1 - 2 - 5 - 6 - 7 - 8 - 3 - 4 … Weapon pylons/racks are numbered from 1 to 4 … Missiles are not
allowed on the innermost stations. Only missiles are allowed on the outermost stations."* — and:
*"I checked the terminology, I did not know it either"*.

Findings: the `.miz`/editor "pylon" 1–6 is a **hardpoint**; each ATGM hardpoint carries one
launcher of 2. Editor presets: "2xB8V20+**8**xATGM" = ATGMs on 1, 2, 5, 6; "2xB8V20+**4**xATGM" = on
1, 6. So **count = per-launcher count × hardpoints, no halving, any aircraft**: CSAR (1, 2, 5, 6)
= 8; "Springfield" (1, 6) = 4; Ka-50 Vikhr (1, 4) = 12.

Numbering on the brief, user's words:

> *"left: racks 1,2 and missile stations 1,2,5,6*
> *right: racks 3,4 and missile stations 7,8,3,4*
>
> *Use "pylon" for racks and "station" for missile station as terms.*
>
> *Note: this is *mi-24 specific*. No other helicopter (that I know of) has this double numbering.
> Gate this on the player aircraft being Mi-24."*
