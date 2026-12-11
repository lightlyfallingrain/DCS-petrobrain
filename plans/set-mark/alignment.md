# BL-19 Set Mark — alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here touches
real hardware.

## Goal check — 2026-12-11

**Verdict:** CONCERNS. Two obvious fillings contradict an expectation: reusing today's `mark_here`
for "mark current position" breaks **E1**, and saying "unable" for a misheard command breaks **E5**.
Both are cheap to settle, and the rest of the goal is sound.

### Why

The pilot needs to pin a place, either where he is now or a spot he has worked out on the chart, to
a short number that he and Petrovich both use from then on. Ask why once more and the answer is
the user's own: *"This allows me to zero in on a location that's somehow important, by chaining
steps. And then 'scan near mark 5' becomes possible and meaningful. As well as 'fly to mark 6'."*

So a mark is a **shared crew reference point on the map**. It is made mostly from chart work: the
bearing comes off the raster chart viewer's rose, and the snail reference off the chart's grid. It
is consumed later by commands that act on the ground there. It is not a contact, and it is not a
record of what Petrovich saw.

### Player expectations

- **E1:** The pilot says "mark current position" (or "mark here" and its variants). Petrovich
  answers "mark N", and mark N is **the point on the ground under the aircraft at the moment the
  pilot released the push-to-talk**. *(derived. PTT-release timing is settled for offset marks only,
  and "on the ground" is settled for offset marks only. Extending both to this form follows from
  the why, but the user has not said it for this form.)*
- **E2:** The pilot says "set mark from mark N bearing B, D km|m". Petrovich answers "mark M", and
  mark M lies where the pilot would plot it on the raster chart viewer: rose lined up on a grid
  line, D measured along B from mark N, on the ground. *(Grid north was accepted by silence,
  explore notes G1.)*
- **E3:** The pilot says "set mark snail Charlie Uniform 5 dash 1 dash 6". Petrovich answers "mark
  M", and mark M is the **centre of that cell**: the same place the chart viewer's snail drawing
  and the MI brief page give for "CU 5-1-6", on the ground. This holds at any depth from 1 to 4.
- **E4:** The only readbacks are "mark N" and "unable, <why>". Petrovich never echoes the numbers,
  the square or a landmark. (Settled.)
- **E5:** When the command was understood but cannot be done, the why is one the pilot can act on:
  "unable, no mark 7", "unable, no waypoints yet", "unable, square not on this map". When the
  command was **not understood**, Petrovich asks again ("say again") and does not say "unable".
  *(This follows the project's settled distinction between the two failures, from the user's own
  memory "Say again vs unable". The user's "mark <N> or unable, <why>" did not address
  misrecognition.)*
- **E6:** Every mark form, old and new ("mark here", "mark target", the three new forms), takes the
  next number from one counter. A number is never reused within a mission, and a new mission starts
  again at mark 1. *(derived. This is what `MissionMemory.reset_for_new_mission` already does.)*
- **E7:** The old wordings keep working. *(derived: they also read back "mark N" rather than today's
  "mark N set". It is one readback for one action.)*
- **E8:** A mark made by any form is a ground point that a later "scan near mark N" or "fly to mark
  N" can use without knowing how the mark was made. *(derived)*

### Open assumptions

- **When "mark current position" samples ownship.** Serves the why: the ownship sample at PTT
  release, as already settled for offsets. Would not: the sample at handler time, which is what
  `mark_here` reads today. At 180 km/h, every second of recognition latency puts the mark 50 m
  behind the spot the pilot named.
- **The height of a "mark current position" mark.** Serves the why: terrain elevation under the
  aircraft (sea level over water). Would not: ownship altitude, which is what `mark_here` stores
  today (`y=ownship.alt_m`). This is calibration case 2 again, a point 300 m above the place the
  pilot means.
- **What "bearing" is measured from when the origin is ownship.** Today's three forms take bearing
  only from a mark (or later a waypoint), and that bearing is measured on the chart, so grid north
  serves the why. But BL-17's earlier wording included *"mark heading 005, 3 km"* from ownship. A
  pilot giving a bearing from his own position reads it off his instruments, which are magnetic,
  not off the chart. Serves the why: the north the pilot actually measured against for that origin.
  Would not: one north for every origin. In the Caucasus, magnetic variation is about 6°, which is
  roughly 1 km of error at 10 km. *(The figures are my own reading of DCS, so treat them as a
  question.)*
- **The word "heading" as a synonym.** BL-17's quoted examples say "heading 015" for exactly this
  offset. Serves the why: accept "bearing" and "heading" alike. Would not: answer "say again" to
  the user's own earlier wording.
- **Snail input without "dash"** ("five one six"), and "zero" or other non-digits. 0 is not a snail
  digit (1–9 only), so a reference containing it is misrecognition or misspeaking and gets "say
  again". It is not "unable".
- **A snail square that is not in this theatre.** Serves the why: "unable, square not on this
  map", with the zone inferred from the theatre (the explore notes found that the letters do not
  repeat within a theatre; still to be verified per theatre). Would not: computing a point in some
  other zone off the map.
- **A computed mark beyond the theatre map** (D large, or chained marks walking off the edge).
  Serves the why: "unable, off the map". Would not: a mark with no ground elevation, or one at
  0 m.
- **Mark precision.** A depth-1 snail mark sits anywhere up to ±16 km from what the pilot meant,
  and a depth-4 mark ±600 m. "Centre point, no area kept" is settled. Serves the why: the mark is
  still the centre, and a later "scan near mark N" may need to know how coarse the mark was (the
  existing `uncertainty_m` slot could carry it without turning the mark into an area). Would not:
  every mark treated as exact. *This only matters for the consumers, so it is noted here for them.*
- **The waypoint origin.** Settled for now as "unable, <why>" until `[[BL-B143]]`.

### Findings

1. **"Mark current position" mapped onto today's `mark_here` misplaces the mark twice.** Lens:
   world truth / purpose.
   - **Assumption:** the new wording is one more pattern on the existing handler, since the user
     said the old wordings stay and multi-pattern rules were built for exactly this.
   - **In the sim:** `body.py` `_mark_here_fn` reads `runner.enrichment.ownship` when the handler
     runs and stores `ownship.alt_m` as the mark's height.
   - **The pilot would see:** a later "scan near mark 3" or "fly to mark 3" acting on a point in
     the air, tens of metres short of where he called it.
   - **Grounded in:** BL-19's settled points ("an offset mark sits on the ground", "offset taken at
     PTT release") and calibration case 2.
   - **Suggests:** the plan states that all mark forms share PTT-release timing and ground height,
     and fixes the old wordings at the same time, since they are one action (E7).
2. **"Unable" vs "say again".** Lens: crew sense.
   - **Assumption:** the readback rule "mark <N> or unable, <why>" taken literally, so a garbled
     snail reference or a missing distance gets "unable".
   - **In the sim:** these are the most likely failures. Speech recognition confuses fifteen and
     fifty, five and nine, and Uniform and Victor.
   - **The pilot would see:** "unable" when the problem was that Petrovich did not catch the
     command, so he does not know to simply repeat it.
   - **Grounded in:** the user's settled distinction ("say again" = not understood, "unable" =
     action unavailable, "unable <because>" best).
   - **Suggests:** keep both replies, each for its own failure.
3. **The terse readback means a misheard number silently makes a wrong mark.** Lens: the
   non-obvious case.
   - **Vignette:** the pilot says "set mark from mark 2 bearing 090, 15 km", recognition hears
     "50", and Petrovich answers "mark 4". Mark 4 is 35 km east, and nothing tells the pilot.
     Likewise, a 5 misheard as 9 at snail depth 3 moves the mark about 3.7 km, and a misheard
     second letter moves it 100 km.
   - **Grounded in:** the user's choice of readback (no echo), which is his to make.
   - **Not a concern against that choice.** It is a question of how he would catch the error: by
     seeing the recognised text somewhere, by marks drawn on the chart viewer later, or by
     accepting the risk.
4. **Which north the F10 map's ruler uses is unverified** (explore notes G1). If the pilot measures
   on F10 rather than on the chart viewer, a grid-north bearing may land several hundred metres off
   at 10 km. This is a question, not a fact: my reading of DCS is not evidence.

### Questions for the user

- When you say "mark current position" at speed, is the mark where you were when you **let go of
  the button**? And is it on the ground below you, not at your height?
- If Petrovich did not catch the command (a garbled number, a "zero" in a snail reference), should
  he say "say again" rather than "unable"?
- A misheard distance or snail digit gives a wrong mark that reads back as just "mark 4". Is that
  acceptable for now, or do you want a way to catch it (the recognised words shown somewhere, or
  marks drawn on the chart viewer)?
- Will marks ever be set **from your own position** by bearing ("mark bearing 045, 3 km")? If so,
  is that bearing off your compass (magnetic) rather than the chart (grid)?
- Should "heading 015" be accepted as well as "bearing 015"? Your BL-17 examples used "heading".
- When you measure on the F10 map instead of the chart viewer, which north do you read the
  bearing against?
- Should the old "mark here" answer "mark 3" too, instead of today's "mark 3 set"?

### Answers (user, 2026-12-11)

Asked as: 1 PTT-release ground point · 2 "say again" for not understood · 3 "unable, not on this
map" for an unknown square / off-map mark · 4 "heading" as a second wording of "bearing", grid
north · 5 old "mark here" reads back "mark N" · A misheard-number risk · B bearing from ownship,
and which north. Verbatim:

> *"1 - yes. Marks are x,y, not z. No altitude.*
> *2 - "say again"*
> *3 - as recommended*
> *4 - accept "heading/bearing" interchangable*
> *5 - as resommended*
>
> *A - acceptable for now. Player should use "1 5 km".*
> *B - I might. Cockpit instruments show true heading. F10 map can show true and/or magnetic as
> player chooses. For now, simply use grid heading."*

So:

- **E1 holds, and is sharpened: a mark is a map point (x, z) with no altitude at all** — not
  "on the ground" (terrain elevation) as `BL-19.md`'s settled list says. That entry's line is
  superseded by this answer. Position taken at PTT release. The old "mark here"/"mark this
  position"/"remember this location" get the same fix.
- **E5 holds**: not understood → "say again"; understood but impossible → "unable, <why>";
  unknown square or off-map → "unable, not on this map".
- **"heading" and "bearing" are interchangeable** in mark commands, both grid north.
- **Old mark wordings read back "mark N"**, like the new ones.
- **Misheard numbers: accepted risk for now.** The player's own mitigation is digit-by-digit
  speech ("1 5 km"), so the distance slot must accept digit-by-digit numbers.
- **North: grid, for every mark bearing, including a future bearing from ownship.** The user's
  F10 note: cockpit instruments show true heading; the F10 map shows true and/or magnetic as the
  player chooses. Grid for now regardless. A bearing from ownship is "I might" — not requested.

## Plan check — 2026-12-11

**Verdict:** ALIGNED

One amendment on file since the plan was written — below the "two or more amendments" threshold
for a whole-plan check, so only the per-amendment trace below.

| expectation | stage | status |
|---|---|---|
| E1 | Stage 3 (ring buffer + `ownship_at_or_before`) and D1/Stage 4 (`y=None` for every mark) | met — PTT-release ownship sample (Stage 3), no altitude at all for any mark kind (D1), matching the user's "x,z, not z[y]. No altitude" answer, which supersedes the goal check's original "on the ground" (terrain elevation) wording |
| E2 | D4, Stage 4 `offset_from_mark` | met — origin mark's own natural UTM zone, grid north, bearing/distance offset then back to DCS coords |
| E3 | D7 (REVISED by Amendment 1), Stage 4 `resolve_snail` | met — cell centre, tries every `(zone, band)` the loaded theatre covers rather than only ownship's own zone, keeping in-bounds candidates and the nearest on a tie (Kola only, per D6) |
| E4 | D2 | met — one readback, `"mark N"`, no echo of numbers/square/landmark, for all five mark forms |
| E5 | D9 (dynamic `"unable, no mark N"` via `mark.exists` + handler `say()`), fixed-wording `unable()` reasons (`OFF_MAP`/`NOT_ON_MAP`/`NO_WAYPOINTS`), Stage 1 grammar non-match → "say again" for `0` digit, 5th snail digit, missing dash, over-ceiling distance | met — the not-understood/can't-do split is preserved end to end; "unable, not on this map" deliberately covers both the unknown-square and off-map-point cases, matching the alignment Q&A's own question 3, which already bundled them |
| E6 | Co-moving Fields section — all five forms route through `MissionMemory.append`'s existing index-minting invariant, unchanged | met — not restated as new plan content, but the mechanism that gives it is named and left untouched, which is sufficient |
| E7 | D2, D3, Stage 5 (`mark_here`/`mark_target` ported to the same `"mark N"` readback) | met |
| E8 | D1 — every mark kind collapses to the same `(x, z, y=None)` shape before it reaches `MissionMemory.append` | met |

### Findings

None. The plan's own Amendment 1 record (distance digit-concatenation, D7's zone-enumeration
revision, U26/U27) is each traced to the exact expectation or settled answer it serves, and no
stage reintroduces a form the goal check or its answers closed off (no terrain-elevation height
for any mark, no echoed numbers, no "unable" for a garbled number).

One borderline point, already a settled user decision rather than a finding: U27 makes an
over-ceiling `distance_m` a grammar non-match → "say again", even though the pilot's sentence was
otherwise fully understood. This sits slightly against E5's "not understood → say again,
understood-but-impossible → unable" framing read literally, but the user accepted it as
recommended (U27) with the ceiling itself described as a backstop against unbounded arithmetic,
not a real distance limit — so it is the user's own call on a case the goal check did not itself
examine, not a plan deviation from an answered expectation.

### Questions for the user

None beyond what the goal check already carries forward (the Kola duplicate-zone case, R3; the
F10-ruler-north question, Finding 4) — neither blocks this plan, both are already named and
accepted as v1 limitations.
