# Waypoints (BL-B143, absorbing MI-9 Stage 2): alignment

DCS World video game add-on (Mi-24P), single-player. Waypoints are in-game map positions; nothing
here touches real hardware. Branch `feature/waypoints`.

## Goal check — 2026-12-13

**Verdict:** CONCERNS. The why is clear and the user's six answers settle most of the shape. Three
assumptions a planner would fill the obvious way break a named expectation: a waypoint's
**altitude** taken as the height of the point to look at (E5); the **mission-start load** sharing
Send's acknowledgement (E3); and **mark rules reused as they are**, which cannot address waypoint 0
(E4). All three are cheap to settle in the plan. None of them needs the user.

### Why

The pilot and Petrovich need to mean the same place when either says "waypoint 3". The pilot
briefs, and perhaps replans, a route. Petrovich has to hold that same numbered list so that the
pilot can use it as a reference while flying: "set mark from waypoint 2…", "scan waypoint 4",
later "fly to waypoint 5". That spares the pilot reading MGRS aloud for points they both already
have on the card.

Asked a second time, the purpose is **shared reference points between crew members, at the cost
of one word and a number**. That makes Send the crew brief. It is not a navigation system:
navigation, including which waypoint is next, stays the pilot's job (user, 2026-11-29). The fields
past position are the pilot's plan for each point. Petrovich holds them because they are part of
what was briefed. They are not instructions he acts on today.

### Player expectations

- **E1** — From mission start, with no action by the pilot, Petrovich holds the mission's own
  route as waypoints **0..N**. **WP0 is where the mission starts** (parking, FARP or air-start
  point), and the rest run on from there (user, 2026-12-04, Q7). The numbers match the brief
  page's `WP<N>` labels, so "waypoint 3" on the card is waypoint 3 to him. Nothing follows the F10
  map's own numbering.
- **E2** — After Send on the brief page, his waypoints are **exactly** the page's: same numbers,
  same positions, same extra fields. The whole list is replaced, and nothing from the previous list
  survives (user, Q2: *"delete all and set all"*).
- **E3** — After **Send**, he acknowledges **once** with the line the user chose, *"Commander,
  updated briefing received"*, from a file the pilot can edit, and a `route-updated` event is
  logged for a future rule (user, 2026-12-10, MI-9 goal-check answers 3 and 5). **The automatic
  load at mission start is silent** and adds nothing to the existing "Briefing ready." *(derived:
  the ack confirms that the pilot's own act arrived; the pilot did nothing at mission start)*
- **E4** — "Set mark from waypoint N, bearing B, distance D" works for **every N from 0 to the
  last**, WP0 included. It answers "unable, no waypoint N" for a number not in the list. It no
  longer answers "unable, no waypoints yet" (`[[BL-19]]` D10, now unblocked).
- **E5** — Anything that **looks** at a waypoint looks at the **ground** there, at DCS ground
  height, the same rule marks follow (`[[BL-19]]` 2026-12-13). Petrovich never looks at the
  waypoint's planned altitude. Whatever "scan waypoint N" turns out to be, it puts his eyes where
  the point is on the terrain. *(derived from the calibration case "unit placed at ownship
  elevation"; whether "scan waypoint N" is in this item at all is a question below)*
- **E6** — "Fly to waypoint N" (if in scope) does what "fly to mark N" does: it turns to the point
  and overflies it. When it reaches the point it does **not** go on to N+1 by itself (user,
  2026-11-29: no next-waypoint tracking).
- **E7** — After a DCS mission (re)start, Petrovich holds the **mission file's** route again and
  the pilot's sent edits are gone. If the pilot wants them back, Send puts them back (user, Q5).
  *Concretely:* on the restart event body-layer already detects (BL-15), the waypoint list goes
  back to what the `.miz` route read gives. A Send made before the restart is not replayed. The
  page keeps its edits, because they belong to the MI run and not to the DCS mission, so the same
  Send button is all the pilot needs.
- **E8** — The pilot has **no** voice command that sets, edits or deletes a waypoint (user,
  *"user has no direct access to set/delete waypoints"*). Marks remain the only spoken way to make
  a reference point.
- **E9** — A route change while "fly to / scan waypoint N" is running is unsupported and ignored
  (user, Q3). *(derived, from "sane values, always")* The running task keeps the point it started
  with. It never jumps to whatever the new list now numbers N.
- **E10** — The extra fields (altitude, speed, time on target, notes, action) are **held and
  readable**, for example from a rule. No present behaviour depends on them. The test card does not
  promise that Petrovich does anything with them. *(derived: none of the named consumers reads
  them yet; see the questions)*

### What the five extra fields are, from the pilot's seat

| field | what it is to the pilot | from the `.miz` | from a pilot edit |
|---|---|---|---|
| **altitude** | The height he plans to fly **over** that point. It is **not** the ground height there | `alt` (metres) **plus `alt_type`** `BARO`/`RADIO`. Without the reference the number means nothing: 300 m BARO over 250 m terrain is 50 m AGL | needs new edit-mode columns on the brief page (MI-9 Stage 1 edits only Place and MGRS) |
| **speed** | Planned ground speed for the leg | `speed`, **m/s** in the file; the pilot reads km/h (units rule) | as above |
| **time on target** | The clock time to be over the point | `ETA` (seconds from mission start) and `ETA_locked`. User 2026-12-08: the author's route times are often **leftovers** ("WP1 ETA = takeoff time") | as above; this is where the field earns its place |
| **notes** | Free text: "IP", "hold behind ridge", "SAM last seen here" | no field of its own; route points do carry an editor **name** ("Attack Point", "Egress Point") | the pilot types it |
| **action** | **Ambiguous** (Finding 4) | DCS `action` is a flight-plan type ("Turning Point", "Fly Over Point", "From Parking Area", "Landing"). Route points can also carry author **tasks** | the pilot's own word for what happens at the point? |

The `.miz` side is already parsed. `miz.tree.RoutePoint` carries `alt`, `alt_type`, `speed`,
`action`, `eta` and `eta_locked`. What is missing is the read path through to body-layer, and the
page columns.

### Open assumptions

- **Which height a waypoint's position has** (E5).
  - Serves the why: ground height at x/z, asked from DCS as a mark's is, with the planned altitude
    kept as its own field.
  - Would not: using `altitude` as the point's height. See Finding 1.
- **Whether the mission-start load is a "Send"** (E3).
  - Serves the why: one replace-all operation, but the ack and `route-updated` are tied to the
    pilot's Send only.
  - Would not: the ack in the shared batch path, which then speaks at every mission start. See
    Finding 2.
- **Waypoint numbering in the rule and action layer** (E4).
  - Serves the why: index 0 is valid.
  - Would not: copying the mark bounds (`lo=1`). See Finding 3.
- **What "DCS data" is at restart** (E7).
  - Serves the why: the route the MI route read gives for the running `.miz`, numbered from the
    start location.
  - Would not: an empty list until MI answers, with no word. If the reload is late, "unable, no
    waypoint 2" for the first seconds is acceptable, but a silently empty list after the route read
    has failed is not. The existing "Unable briefing." covers the failure.
- **A sent waypoint that lies off the theatre.** MI's MGRS path lost its region refusal on
  2026-12-11, so a mistyped square can reach Send.
  - Serves the why: the ack still reflects what he actually holds. An off-map waypoint is refused
    when something tries to act on it ("unable, off map", as `mark.add`), or Send says it was not
    taken.
  - Would not: an ack followed by a fly-to toward a point 400 km away. "Sane values, always"
    applies here.
- **Where the ack text lives.** The user said "in rule file". The rule engine (`[[BL-17]]`) now
  exists, but it has only `when.speech` and no event listener.
  - Serves the why: any file the pilot can edit without code, as the MI-9 outline recommended.
  - Would not: hard-coded text.
- **Mission-phase anchoring.** MI phases key on `waypoint_index` (`[[BL-7]]`).
  - Serves the why: leave it untouched, as BL-B143 says. Today it feeds only a ranking tie-breaker.
  - Would not: re-pointing phases at the sent list's indices without re-anchoring them by place.
    Carried over from MI-9 and low-urgency.

### Findings

1. **"Altitude" is the planned flight height, not where the point is** — lens: World truth /
   Unit of action
   - **Assumption:** a waypoint now has a height (`altitude`), so a planner hands it to
     `point.scan(x, z, alt_m, …)` or uses it as the mark-from-waypoint origin height.
   - **In the sim:** a waypoint at 300 m RADIO over a valley floor at 200 m MSL. "Scan waypoint 3"
     aims the eyes and binoculars at a point 300 m (or 500 m) above the ground.
   - **The pilot would see:** Petrovich searching empty sky over the point. Near the point, the
     depression angle is wrong by tens of degrees.
   - **Grounded in:** calibration case 2 (ownship elevation) and `[[BL-19]]`'s 2026-12-13 decision
     that a mark's height is DCS ground height (`land.getHeight`) and nothing else.
   - **Suggests:** waypoints get ground height the way marks do, for the whole list, ready before
     takeoff. `altitude` stays a plan field with its BARO/RADIO reference. Until the ground height
     is known, a look at a waypoint is refused, as `scan_mark` does.
2. **One replace path makes Petrovich acknowledge a Send nobody made** — lens: Crew sense
   - **Assumption:** the mission-start load and the pilot's Send are the same "delete all, set all"
     batch (user Q1/Q2), so the ack and `route-updated` fire inside it.
   - **In the sim:** every mission start, on the ramp. "Briefing ready." and then "Commander,
     updated briefing received", when the pilot has updated nothing.
   - **The pilot would see:** a line that lies about what happened. The event a future rule
     listens to also fires on every restart.
   - **Grounded in:** the user's words. Ack and trigger were for "a button press on briefing page"
     (2026-12-10). Mission start already has its own trigger (`mission-start`).
   - **Suggests:** the ack and `route-updated` belong to Send only. The load at mission start is
     silent, or uses its own event name if a rule ever needs it.
3. **Reused mark rules cannot reach WP0** — lens: Unit of action / the non-obvious case
   - **Assumption:** "use mark structure as basis", so waypoint actions copy the mark ones.
     `mark.from_waypoint` is already declared with `origin_index` `lo=1`, and `scan_mark` checks
     `index >= 1`.
   - **In the sim:** "set mark from waypoint zero, bearing 090, 2 km". The pilot wants a point 2 km
     east of the FARP he took off from.
   - **The pilot would see:** "Action file error." (a range violation), or "say again".
   - **Grounded in:** the user's numbering, *"starting from zero"*, WP0 = start location
     (2026-12-04, 2026-12-13), against `rules/actions.py`'s current `from_waypoint` bounds.
   - **Suggests:** waypoint indices are 0-based everywhere: action bounds, rule checks, readbacks.
     The plan should also check that the speech slot hears "waypoint zero".
4. **"Action" means two different things** — lens: Purpose / Bounded knowledge
   - **Assumption:** `action` is copied from the `.miz` route point's `action` field.
   - **In the sim:** that field is DCS's flight-plan type: "Turning Point" on nearly every point,
     "From Parking Area" on WP0, "Landing" on the last. The pilot would more likely mean a crew
     action at the point, such as "IP", "attack", "scan" or "land". Route-point **tasks**, the other
     obvious source, can hold author scripting (Mission Interpreter must filter author-only
     knowledge).
   - **The pilot would see:** a column of "Turning Point". Or worse, an author's hidden task
     surfacing as something Petrovich "knows".
   - **Grounded in:** the user's one-word list. Which meaning applies is a question.
   - **Suggests:** settle the meaning before the schema exists. If it is a crew action that
     Petrovich should one day *do* at the point, note that a trigger would need "we are at WP N",
     which brushes against the no-tracking rule, and decide that later.

**Vignette (off the happy path).** At a FARP near Hama, the pilot inserts a WP2 behind a ridge,
deletes the author's WP4, and presses Send. He hears the ack once. He lifts off, then has to
restart the mission after an engine-start mistake. On the restart, Petrovich holds the author's
route again, and his WP2 is now the author's WP2, 6 km from the ridge. The page still shows the
edit. The pilot says "scan waypoint 2" and Petrovich looks at the author's point. That is E7
working as the user chose: *"MI will resend if user so chooses"*. But it only works if the pilot
knows he must press Send again, which raises the first question below. In the same flight, "set mark
from waypoint 0, bearing 270, 1 km" must work (Finding 3), and "scan waypoint 2" must look at the
ground (Finding 1).

Lenses with nothing further: Whose job (E6 and E8 hold the line), the Envelope (applies only
through Finding 1's height).

### Questions for the user

1. After a DCS restart, Petrovich goes back to the mission's route. Should anything tell you
   (Petrovich saying "mission route", or the page showing "not sent"), or will you remember to press
   Send again?
2. **Action**: do you mean DCS's own waypoint type ("Turning Point", "Fly Over Point"), or your own
   word for what happens there ("IP", "attack", "land", "scan")? If yours, a fixed list or free text?
3. Altitude, speed, time on target and notes: should you be able to edit them on the brief page now,
   or are they `.miz`-only until a later stage?
4. Should notes start from the editor's waypoint names ("Attack Point", "Egress Point"), or be empty
   unless you type them?
5. Time on target: shown as mission clock time ("14:32"), or as minutes after mission start? And
   should a `.miz` time the author left unset or stale count as blank?
6. Which consumers belong in this item: only "set mark from waypoint N", or also "scan waypoint N"
   and "fly to waypoint N" now?
7. "Fly to waypoint N": heading only, like "fly to mark", or should it also take up the waypoint's
   planned altitude and speed?
