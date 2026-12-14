# MI brief page, editing the Navigation plan: alignment

DCS World video game add-on (Mi-24P), single-player. Branch `feature/mi-brief-nav-edit`.

## Goal check — 2026-12-10

**Verdict:** CONCERNS. The goal makes sense and the why is clear. Two storage and lifetime
assumptions, filled the obvious way, would break E5 and E9 without anyone noticing. Both are cheap to
settle now.

### Why

The mission author's route is rarely the route the pilot means to fly. The pilot replans in the
briefing: he adds a turn point behind a ridge, drops a leg, or moves an IP. He needs a nav card that
recomputes, so that his own plan has correct courses and distances (**stage 1**). Then he wants his
crewmate to know that plan too, the way a pilot briefs his operator before engine start, so Petrovich
works from the route actually being flown and not the stale one in the `.miz` (**stage 2**).
Asking why a second time gives the purpose: **one shared route between pilot and Petrovich**. The
page is the pilot's kneeboard, and "Send" is the crew brief.

This keeps the ownership in "Whose job is whose": the pilot owns navigation and edits the route.
Petrovich only *knows* it, by number, as reference points (`[[BL-B143]]`: *"No need to keep track of
which waypoint is next, that is players task"*). Knowledge the pilot hands him is legitimately
perceived knowledge, so it does not make him omniscient.

### Player expectations

Stage 1 (page only):

- **E1** — In edit mode the pilot can change Place and MGRS on any row except WP0, delete any row
  except WP0, and insert a row between two rows. WP numbers renumber in order at once (user's words).
- **E2** — After an MGRS entry, the courses and distances of **both** legs that touch the row (in and
  out) update right away. After a delete, the two neighbours join into one leg with its own
  course and distance (user: *"Course and distance computed and updated automatically"*).
- **E3** — Toggling Edit → Done without changing anything leaves every number identical to the
  read-only table: same true course and same distance, with no drift of a degree from a different
  conversion. *(derived: the pilot compares rows, and a number that moves when nothing was touched
  cannot be trusted)*
- **E4** — A Place the pilot typed stays as typed. A blank Place is filled from the world model, and
  left blank if nothing qualifies (user: *"stay what user typed. if bla[nk], look up"*).
- **E5** — The edited plan survives a browser refresh. A **new MI run** of the mission shows the
  mission's own plan again (user: *"browser page refresh - yes. New run of MI - no"*).
- **E6** — An MGRS that cannot be parsed, or that lies outside the theatre, is visibly refused on
  that row. It never produces a course or distance, and it never ends up in the plan.
  *(derived: "sane values, always" applies to what stage 2 will send to Petrovich)*
- **E7** — The pilot can tell at a glance that the page shows his edited plan and not the mission's
  own, because a row he changed or added is distinguishable. *(derived, a question: MI-8 kept "an
  edited value distinct from what was read from the file" possible, and the user has not said
  whether that should show)*

Stage 2 (Send → Petrovich):

- **E8** — After Send, Petrovich acknowledges in a short crew line that he has the new route, and
  only once per Send. *(the user's "acknowledge he has them"; the wording is a question)*
- **E9** — After Send, Petrovich's waypoints are exactly the page's waypoints: same numbers, same
  positions. "WP3" means the same place to both crew members for the rest of that mission.
  *(derived from the why)*
- **E10** — Send fires a named event that a later custom rule can hook. Nothing the pilot sees
  depends on a rule existing today, because rules wait on `[[BL-17]]`/`[[BL-B95]]` (user: *"Fire a
  trigger so that a custom rule can be written"*).
- **E11** — Send does not make Petrovich start navigating: no "next waypoint" tracking, no steering
  calls (`[[BL-B143]]`, user 2026-11-29).

### Open assumptions

- **Where the edit lives, and what it is keyed by** (E5).
  - Serves the why: an edit belongs to *this MI run* of the mission, so a new MI run clears it.
  - Would not: keying it by mission (the `.miz` hash / page key) in browser storage or the MI store.
    Re-running MI on the same `.miz` then brings the old edits back. That is Finding 1.
- **What happens to Petrovich's edited route when DCS restarts the mission without a new MI run**
  (E9).
  - Serves the why: he and the page agree after the restart, either both on the edit or both on the
    mission's plan.
  - Would not: the existing reset path. That reloads the `.miz` route into him while the page still
    shows the edit. That is Finding 2.
- **What "his knowledge of the waypoints" is** (E9).
  - Serves the why: the one route body-layer already holds from MI (`mission_reading.route`), which
    is also the route `[[BL-B143]]` will read when it lands.
  - Would not: a second, edited-route copy beside it that no consumer reads. The ack would then be
    true and the knowledge unused.
- **Mission-phase anchors after insert or delete.** MI phases are keyed by `waypoint_index` (`[[BL-7]]`
  tracker).
  - Serves the why: a phase stays with the *place* it was briefed at, so inserting WP2 moves "target
    area" from WP3 to WP4.
  - Would not: keep the old index, which silently re-anchors the phase to a different point. Today
    this feeds only a ranking tie-breaker in `get_situation`, so the pilot would barely notice it.
    It is listed so the planner does not have to rediscover it.
- **MGRS forms accepted** (E1, E6).
  - Serves the why: whatever the pilot reads off the F10 map, at its precision settings, with or
    without zone and spaces.
  - Would not: only full 10-digit with zone.
- **Sending while the mission is not live, or sending twice.**
  - Serves the why: Send refuses visibly when Petrovich is not reachable, and a second Send replaces
    the first and is acknowledged again.
  - Would not: a silent no-op.

### Findings

1. **"New MI run resets" is easy to build as "never resets"** (lens: Purpose / the non-obvious
   case)
   - **Assumption:** edits are stored per mission key, the same key the page uses for images
     (`/brief/<key>/...`).
   - **In the sim:** the pilot re-runs MI on an unchanged `.miz`, for example after a model change
     or a failed run. The key is the same.
   - **The pilot would see:** his old edits on a fresh brief, which contradicts his own answer 4.
   - **Grounded in:** the user's words in `explore-notes.md`.
   - **Suggests:** the planner ties the edit to the run (or clears it when a run completes), not to
     the mission key.
2. **A DCS mission restart can split the crew's route** (lens: Crew sense / the non-obvious case)
   - **Assumption:** stage 2 writes the edit into body-layer's mission reading, and the existing
     restart path is left as it is.
   - **In the sim:** the pilot sends his route, crashes or restarts the mission, and body-layer
     resets mission state and re-reads the `.miz` route (`belief/briefing.py`, `_advance_on_reset` →
     route read). There may be no new MI run, so the page still shows his edits.
   - **The pilot would see:** a page that says WP3 is the ridge, while Petrovich's WP3 is the
     author's point. Nothing tells him they differ.
   - **Grounded in:** current body-layer reset behaviour plus E9. Which way it should resolve is a
     question for the user.
   - **Suggests:** decide it explicitly. Either Petrovich re-receives the edit after the restart
     (automatically, or with "Send again"), or the page shows that he holds the mission's plan.
3. **Stage 2's knowledge has no reader yet** (lens: would the pilot notice and use this?)
   - `[[BL-B143]]` (waypoints as reference points for scanning, marks and "fly to") is deferred *"Not
     yet"*. After Send the pilot hears an acknowledgement, but nothing he can ask or hear changes
     yet. This is not a reason to stop: the user asked for exactly "update his knowledge and
     acknowledge", and it builds the input BL-B143 needs. The plan should store the edit *where
     BL-B143 will read it* (open assumption 3), and the card should not promise more than the ack.

Lenses that found nothing to report are Bounded knowledge (the pilot tells him, so the knowledge is
legitimate), Whose job (E11 holds the line), World truth (MGRS → DCS planar, with the existing
`atan2` course convention, per E3) and the Envelope (not applicable).

**Vignette, the off-path case.** On the ground at Hama, the pilot types a 4-digit MGRS for a new
WP2 straight off the F10 map ("CK 12 67"). The page has to either accept it at 1 km precision or
refuse it on the row. It must never treat it as the 10-digit "CK 12000 67000" without saying so,
which would put the point several hundred metres away with confident course numbers. Then he
deletes WP4. WP5 becomes WP4, and the leg WP3→WP4 recomputes. He clicks Send and hears "Copy, new
route, five waypoints." He restarts the mission after an engine-start mistake, which is Finding 2.

### Questions for the user

1. A re-run of MI on the **same** `.miz` also wipes your edits. Is that right? (Your "New run of MI -
   no", read literally.)
2. If DCS restarts the mission after you have sent a route, should Petrovich keep your sent route,
   go back to the mission's, or should the page tell you he needs it sent again?
3. What should his acknowledgement sound like: just "Copy, new route, N waypoints", or a short
   read-back of what changed ("WP2 added, old WP4 deleted")?
4. Is a '+' wanted after the last row, to add a waypoint at the end of the route?
5. Should edited or added rows look different from the mission's own rows?
6. Which MGRS forms must the field take: full 10-digit only, or also the shorter forms the F10 map
   shows (4/6/8-digit, zone omitted)?
7. ETA: you kept it "especially when player editing is built", but the table has no ETA now. Is it
   part of this work, or later?

## Plan check — 2026-12-10

**Verdict:** CONCERNS (one gap worth closing before Implementer; everything else traces cleanly).

Verified against the actual code, not just the plan's own "Already on file" claims:
`_build_nav_table`'s planar `atan2`/`hypot` leg math and `_route_point_name`/`_mgrs_from_world_ref`
exist exactly as cited (`mission-interpreter/src/schema/briefing_facts.py:482,565,582`);
`wgs84_to_mgrs` exists in `world-model/src/coordinates/mgrs.py` with no inverse (the gap the plan
fills is real); `RunManager.announce_mission_start` fires on every `PUT /missions/{key}`
(`mission-interpreter/src/service/runs.py:226`), confirming `run_id` is the only way to tell "same
file, new run" apart; `feature_layer_bbox` exists in `world-model/src/store/reader.py:132`;
`_nav_table`/`renderNavTable` key rows by waypoint index exactly as described.

| expectation | stage | status |
|---|---|---|
| E1 (edit Place/MGRS, delete, insert, WP renumber) | Stage 1 static page + nav-recompute | met — "sends the whole current array ... shifts every later index" is the renumbering, done by resending the full array rather than patching one row |
| E2 (both touching legs update; delete joins neighbours) | Stage 1 nav-recompute | met — explicit design note ties this to sending the whole array, not just the touched row |
| E3 (Edit→Done with no change, no drift) | Stage 1 static page + `_leg_bearing_distance_m` factor-out | met, strongly — built structurally: nav-recompute is never called if nothing changed, and the factored formula is shared with the read-only table, not reimplemented |
| E4 (typed Place stays; blank Place looked up, else blank) | Stage 1 `recompute_nav_table` | met — reuses `_route_point_name` verbatim for the lookup, typed text is never touched |
| E5 (survives refresh; new MI run resets) | Stage 1 `localStorage` keyed `(mission_key, run_id)`, U1 | met — resolves alignment.md Finding 1 as recommended and user-approved |
| E6 (bad/out-of-theatre MGRS refused, never produces course/distance or enters the plan) | Stage 1 `complete_mgrs` + `recompute_nav_table` error path | met at the data layer, gap at the UI layer — see Finding 1 |
| E7 (edited/added rows distinguishable) | Stage 1 static page, `edited` flag | met |
| E8 (ack once per Send) | deferred → Stage 2 outline ("Acknowledgement text") | deferred correctly — the target entry names the expectation and the ack-text decision (config file, not hard-coded) |
| E9 (Petrovich's waypoints exactly the page's) | deferred → Stage 2 outline ("Send") | deferred correctly — names `MissionReading.route` as the home and leaves the two transport shapes as an explicit open question, not a silent pick |
| E10 (named event for a future rule) | deferred → Stage 2 outline ("Named event") | deferred correctly — names the event and its non-consumer today |
| E11 (Send never starts navigation/steering) | deferred → Stage 2 outline ("Named event": "nothing behavioural beyond the log + the spoken ack") | deferred, and the one line present already affirms it rather than staying silent |

### Open assumptions check

All five of alignment.md's open assumptions are either settled this stage or explicitly carried
forward, the way the goal check asked:

- **Edit storage/key** — settled by U1, resolves Finding 1 as the user approved.
- **DCS restart vs. sent route** — correctly left alone: the user's own goal-check answer 2 was
  "ignore for now, ask again when send is implemented," and Stage 2's outline lists it again
  verbatim ("Mission-restart reconciliation") rather than quietly deciding it.
- **What "his knowledge of the waypoints" is** — Stage 2 outline names `MissionReading.route` as
  the home and states the write-path is unresolved; not decided here, which is correct for an
  outline-only stage.
- **Mission-phase anchors after insert/delete** — carried forward verbatim in the Stage 2 outline
  ("low-urgency, but real").
- **MGRS forms accepted** — settled by goal-check answer 6 / U3: three forms, 5+5-digit, context
  fallback to the previous row, short-form errors are the pilot's own responsibility.

### Findings

1. **A refused row's error has nowhere to show** — lens: the pilot would see
   - **Assumption:** `recompute_nav_table` attaches `error: str` to a failed row, and the two
     legs touching it render "—", same as any other empty value.
   - **In the sim:** the pilot types a 4-digit MGRS or one that resolves outside the theatre. The
     row's course/distance go to "—" — exactly what an unedited blank row, or a row still waiting
     on its debounce, also shows.
   - **The pilot would see:** a dash, not a refusal. E6 asks for "visibly refused," which a blank
     cell does not deliver — nothing distinguishes "rejected, fix it" from "not computed yet."
   - **Grounded in:** `plan.md`'s "Static page" bullet list, which specifies the debounce, the
     `edited` marker and the re-render of course/distance/MGRS, but never mentions rendering the
     `error` field the server already sends per row.
   - **Suggests:** the Implementer render `row.error` on the row itself (text under the field, or
     a border state distinct from the `edited` accent) — the data already exists server-side;
     only the static-page spec is missing it. Cheap to add at Stage 1 implementation, expensive to
     notice only live.

### Questions for the user

None beyond alignment.md's own open items (7, still unanswered: ETA column timing) — Finding 1 is
a plan-completeness gap for the Implementer to close, not a decision only the user can make.

