# BL-15 Stage 2 — behaviour alignment

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; everything here
concerns the simulated Mi-24P and its AI crewmate, nothing real.

## Goal check — 2026-12-04

**Verdict:** CONCERNS

Inputs: `body-layer/ROADMAP/BL-15.md`, `plans/bl15-mission-start/explore-notes-stage2.md` (decisions
1–13, 2026-10-19, and "Picked up again, 2026-12-04"), `todo/todo/X-T29.md` row 8,
`body-layer/ROADMAP/BL-B143.md` (folded in by user direction 2026-12-04: *"BL-15 is a good time to
make sure we get the waypoints into Petrobrain"*), `mission-interpreter/` (CLAUDE.md, RUN.md, roadmap
index incl. the 2026-09-24 acceptance), the mission-start Hook, the 2026-10-19 theatre research note,
`body-layer/src/body.py` (how `--mission-understanding` is loaded today).

### Why

Today the Mission Interpreter is a desk chore that is never done: *"there's really no existing files
to pick up"* (user, 2026-12-04). So Petrovich has never flown a sortie knowing the mission — not its
task, not its threats, not even its waypoints. Asked why once more: the purpose is **shared mission
knowledge between the two crew members** (decision 2: *"verify both crew knows the mission"*), which
a real front-seater brings to the aircraft because he sat through the same briefing. Stage 2 makes
that knowledge exist for every mission the pilot cold-starts, **for that mission and no other**,
with no action outside the cockpit beyond answering MI's questions; "briefing ready" tells the pilot
it is there. The walk-through that *uses* it is a later task (user, 2026-12-04, Q3), and the
waypoints are the first part of it that later consumers (scan pointing, marks, fly-to) will lean on.

```mermaid
flowchart TD
  S[Mission start in DCS] --> C{cold start?<br/>engines off, on the ground}
  S --> X[previous mission's reading,<br/>route included, is gone]
  C -- no: hot / air start --> H[no run, no questions,<br/>no announcement<br/>Q2: waypoints?]
  C -- yes --> K{reading of THIS file<br/>current?}
  K -- yes: restart / unchanged --> R[reading reused at once<br/>Q1: say 'briefing ready' again?]
  K -- no: new or edited --> M[MI runs, ~1–3 min]
  M -- has questions --> Q["'mission questions, commander'<br/>answers at MI's console"] --> B
  M -- done --> B["'briefing ready' (once)"]
  M -- fails --> F["'unable briefing, &lt;reason&gt;' (once)"]
```

### Player expectations

- **E1** — On a cold start of a mission not read before, the pilot does nothing outside the cockpit
  to get it read; during the startup, a few minutes in, Petrovich says **"briefing ready"**, once.
  (User's original request; timing is MI's measured 1:12–3:19 min:s against a Mi-24P cold start —
  the latter's length is `(derived)`.)
- **E2** — When MI has questions, Petrovich says **"mission questions, commander"** once; the
  questions are waiting in a console on the machine where MI runs, where the pilot can find and
  answer them; "briefing ready" follows. (Decisions 3 and 9.)
- **E3** — Restarting the same, unchanged mission does **not** read it again and asks no questions
  again; the existing reading is in force for the restarted mission. (User, 2026-12-04: *"restarting
  same mission to be ignored, the file is read already"*.)
- **E4** — A mission saved since its last reading is read afresh at its next cold start. (Decision 4.)
- **E5** — A hot start (engines running at mission start, on the ramp or in the air) runs no reading,
  asks nothing, announces nothing. (Decisions 1 and 8.)
- **E6** — Petrovich never holds, uses or announces a reading — **route included** — of any mission
  other than the one being flown. Switching missions, the old reading is gone at mission start,
  exactly as Stage 1 wipes belief; a reading that finishes after the pilot has moved on is neither
  announced nor loaded. `(derived)` from BL-15's own why: *"Petrovich reporting contacts from a
  mission that no longer exists is the clearest possible break of 'never omniscient'."*
- **E7** — If the reading cannot be made (Ollama down, model not pulled, no world model running for
  this theatre, file not received, MI error), the pilot hears that once, early, as **"unable"** with
  a reason in a word or two — never silence that sounds like "still working". `(derived)` from the
  project's *"say again" vs "unable"* rule.
- **E8** — Images inside the mission (briefing map pictures, kneeboard pages) arrive on the MI side
  intact and are kept with the reading; nothing in this stage claims Petrovich has looked at them.
  (User, 2026-12-04, Q1: *"there may be relevant images in the mission briefing"*.)
- **E9** — Nothing only the mission author could know reaches Petrovich by the new path. The file
  enters MI by its existing front door and the filter is unchanged. (Root `CLAUDE.md` invariant.)
- **E10** — Making the reading never costs Petrovich his voice or brain in flight: model work for the
  reading happens on the ground. (Standing user rule: model swaps only at briefing time, on the
  ground, or with the player's permission — never mid-flight.)
- **E11** — **Waypoints.** After a mission's reading is in, Petrovich knows *that* mission's
  waypoints by number as fixed reference points, from the MI route only, and never decides which one
  is next (BL-B143, user 2026-11-29). The route is replaced at every mission start, never carried
  over (E6). The numbers mean what the pilot sees — which numbers those are is a question (Q7).

### Open assumptions

- **Which file is "the mission".** Serves the why: the `.miz` the pilot loaded, by its own path on
  the DCS box. Would not: a temporary copy DCS flies from (the Mission Editor's "Fly" may play a temp
  file — my DCS knowledge, **unverified**; `DCS.getMissionFilename()` has never been probed, research
  note 2026-10-19 finding 2), or the live `env.mission` table over the proven bridge — the "reuse
  what exists" pull, which drops the images (E8) and the dictionary/kneeboard members.
- **Which timestamp.** Serves: the mission file's own last-modified time *on the DCS box*, carried
  with it, compared to the source time recorded with the cached reading. Would not: the time the copy
  was written on the Mac (always newer: every start re-reads, breaking E3), or Windows time against
  Mac time (two clocks).
- **What "same mission" means for a restart before MI finished.** Serves: a run already going for
  this file is the run for the restart too. Would not: "no cached reading yet, so start one" — a
  second run and a second set of questions (breaks E3).
- **What a mission start does to the loaded reading.** Serves: clear first, then load only this
  mission's. Would not: today's behaviour — body-layer loads `--mission-understanding` once at
  start-up and nothing replaces or clears it — with "replace when a new one arrives" added on top.
- **What "cold" is tested on.** Serves: engines off *and* on the ground at mission start (decision 8).
  Would not: the existing on-ground flag alone, which calls a hot ramp start cold (breaks E5).
- **Where the questions appear.** Serves: an interactive console the pilot can walk to. Would not: a
  background service whose questions land in a log or block on a stdin nobody sees — "briefing ready"
  then never comes and nothing says why (E2, E7).
- **When "briefing ready" is spoken.** Serves: as soon as ready, on the ground, through whatever path
  lets a crew notice be heard during startup. Would not: a path gated like contact callouts, which
  the pilot has silenced or which is suppressed before take-off (BL-B82's "no scanning before
  take-off" — the notice is not scanning). `(derived)`
- **Where received missions are stored.** Serves: outside version control — third-party campaign
  missions are gitignored by standing rule (`mission-interpreter/CLAUDE.md`, Testing). Would not: a
  tracked directory in the repo.
- **Which images count as crew knowledge** — see Finding 5.

### Findings

1. **The previous mission's reading survives every case where this mission makes none** — lens:
   Bounded knowledge / non-obvious case. **CONCERN, contradicts E6 and E11.**
   - Assumption: a new reading replaces the old one when it arrives.
   - In the sim: hot start (no run, E5), MI failure (E7), MI still running, or a restart onto a
     different mission all leave no new reading — so the old one, task, threats and **waypoints**,
     stays loaded into the new mission.
   - The pilot would see: on an air-start test sortie after a cold-start mission, "from waypoint 2"
     (once marks exist) resolves to the *previous* mission's waypoint 2.
   - Grounded in: `body.py` loads the artifact once at start-up and holds it for the process's life;
     BL-15's why; Stage 1's reset list (BL-B68) predates any per-mission reading.
   - Suggests: the reading is part of Stage 1's clean slate — gone at every mission start, then
     loaded only for this mission.

2. **"Timestamp" filled the obvious way breaks the restart rule** — lens: World truth. **CONCERN,
   contradicts E3 (or E4).**
   - Assumption: compare the mission file's timestamp with the cache file's timestamp.
   - In the sim: the file is edited on Windows; the cache lives on the Mac. If the timestamp read is
     the received copy's, every start re-reads (E3 broken); across two clocks, an edit can be missed
     (E4 broken). If DCS flies an editor-launched mission from a temp copy (unverified), the path and
     the time both change on every start.
   - The pilot would see: questions and a 1–3 min wait after every restart; or a stale briefing
     after an edit.
   - Grounded in: decision 4's own words (*"if mission file timestamp is newer than cached MI file
     timestamp"*) — the user's intent is "edited since it was read", and that is the contract.
   - Suggests: investigator probe of `getMissionFilename` and of what file an editor-launched flight
     names, before the cache key is planned.

3. **A restart (or a switch) during the run** — lens: Non-obvious case. **CONCERN, contradicts E3
   and E6.**
   - Vignette: pilot loads M04, MI starts; at 0:40 min:s he crashes taxiing and restarts. No cached
     reading exists yet, so the obvious rule starts a second run: two sets of questions on the
     console, two "briefing ready". Or he quits to M06 instead; M04's run finishes during M06's
     startup and Petrovich says "briefing ready" for the wrong mission.
   - Grounded in: the user's restart rule; mission start fires on every restart (*"restart equals
     start in DCS"*, 2026-10-19 sortie).
   - Suggests: a reading belongs to the mission start it serves; one run per file at a time; a
     result is announced only if its mission is still the one being flown.

4. **"Briefing ready" promises a briefing that does not exist yet** — lens: Crew sense. Not a
   concern: the user chose to stop here (Q3, 2026-12-04).
   - A crewmate who says "briefing ready" invites "go ahead". With no walk-through, "Petrovich,
     briefing" today gets "say again" (not understood), the wrong answer: it was understood and is
     unavailable. Mission phase still reaches nothing in flight (BL-W19, reopened 2026-12-03:
     `get_situation` not in the brain's tools). So the notice's real value in this stage is status:
     the reading is done, and the chain worked. See Q6.

5. **The whole file carries more than the briefing** — lens: Bounded knowledge. Not a concern for this
   stage (nothing reads images yet), but a boundary to write down before anything does.
   - In the `.miz`: per-side briefing pictures (`pictureFileNameB`/`R`/`N`), `KNEEBOARD/IMAGES/`,
     and a flat pile of `.png`/`.ogg` in `l10n/DEFAULT/` — some of them shown or played by triggers
     mid-mission (`mission-interpreter/research/2026-09-12-miz-validation-against-real-sample.md`).
   - Crew knowledge: the player's own side's briefing pictures and the kneeboard pages. Author-only:
     the other side's briefing pictures, and any picture or sound a trigger reveals later — a
     scripted reveal is exactly what MI's filter exists to keep out.
   - Note: MI already assumes the player is blue (it reads only "Blue task"); the image selection
     would inherit that.

6. **The author filter can remove the pilot's own route** — lens: Non-obvious case / Unit of action.
   Pre-existing in MI, surfaced by the waypoints scope.
   - `filter/crew_available.py` drops any group flagged `hidden`, `hiddenOnPlanner` or
     `hiddenOnMFD`. If a mission author hides the *player's own* group on the map (done to hide it
     from the F10 map, not from its crew), ownship resolves to unknown and the route — the waypoints
     — comes out empty. Hiding a group from the map hides it from others, never from its own crew.
     How common this is in the user's missions is a question (Q9).
   - The route itself is otherwise safe: the compact route carries index, position and place name
     only, not waypoint actions/tasks, which are author scripting.

7. **Hot and air starts lose the waypoints** — lens: Purpose. Interaction of E5 with E11.
   - The user flies probes and many tests from an air start (standing note: 9K113 probes need a warm
     guidance unit). Decision 1 skips the MI phase there, and with it the waypoints that marks and
     fly-to will need. The route is the deterministic part of MI (no model, no questions, seconds,
     though it uses the world model for place names), so decision 1's reasons — minutes of model
     time, a console trip — do not apply to it. Only the user can say whether a hot start should
     still know the waypoints (Q2).

8. **Questions and the cockpit** — lens: Crew sense / Whose job. Accepted as temporary (decisions 3
   and 9); noted so a planner does not make it worse. Answering means leaving the cockpit (in VR,
   taking the headset off) mid-startup. MI-5 in practice asks only threat confirmations (2026-09-24
   acceptance). A mission edited often re-asks the same confirmations after each edit (E4 × decision
   3); that is the design as decided, not a defect.

9. **Model time on the ground** — lens: The envelope. A first run of a session paid about 2 min of
   model load (3:19 vs 1:12 min:s, measured with `qwen3:14b`; `inkling-2-mini` unmeasured for MI).
   Petrovich's brain shares the same Ollama during startup; slower answers on the ground are within
   the user's rule, a model swap after take-off is not (E10). What happens at lift-off with MI still
   running or waiting on answers is open (Q4).

### Waypoints (BL-B143) in this work

- **What "get the waypoints into Petrobrain" must mean once MI runs per mission:** the route arrives
  with every cold-start reading, is cleared at every mission start, and is never the previous
  mission's (E6, E11, Finding 1). That part *is* this work — it is the same artifact on the same path.
- **The read path ("waypoint N" → position, a state param over belief)** is BL-B143's only remaining
  content. Its consumers (BL-B89 scan pointing, BL-17 marks, fly-to) are all later, so built now it
  is verifiable by tests only, not in the cockpit. The user's words "get the waypoints into
  Petrobrain" read as availability, but they also un-defer an item marked "Not yet". Q8 asks.
- **Numbering** is a question for the user (Q7), and must be settled before anything speaks or hears
  a waypoint number.
- **Mission Planner edits** made on the briefing screen are not in the file and so not in the route.
  The user ruled that acceptable on 2026-11-29 (MI route only); not re-asked.

### Questions for the user

1. After a restart of the same mission, should Petrovich say "briefing ready" again (it is the only
   cue that the reading is in force), or stay silent?
2. On a hot or air start, should Petrovich still know the waypoints — from an existing reading of that
   mission, or from a quick model-free read of the route — with no briefing, questions or
   announcement?
3. If MI fails, is one "unable briefing, <reason>" early in the startup what you want to hear?
4. If you lift off while MI is still running or still waiting for your console answers: let it finish
   and announce in flight, or drop it for this sortie?
5. If you never answer the console questions, should the reading wait for you indefinitely, or finish
   without the answers at some point (take-off, a time limit)?
6. Until the walk-through exists, what should "Petrovich, briefing" get — "unable, briefing not
   ready" or similar?
7. Waypoint numbers: does "waypoint 1" mean the number the Mission Editor and F10 map show for your
   route — and is the take-off / start point waypoint 0 there?
8. Waypoints: is it enough in this work that the right mission's route is loaded every time, or do
   you also want "waypoint N" usable by name now, ahead of marks and scanning?
9. Do the missions you fly ever hide your own group on the map? (MI would then lose your route.)
10. Images: is keeping them enough for now, or do you expect this reading to use them already — and
    which matter: briefing map, target photos, kneeboard pages?
11. Do you start test missions from the Mission Editor's "Fly" button, or from the mission/campaign
    menu? (It may decide which file DCS names.)

## Plan check — 2026-12-04

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the Mission
Interpreter and Petrovich simulate crew cognition for the simulated Mi-24P. Nothing here controls
real hardware.

Checked against `plans/bl15-mission-start/plan-stage2.md` at `3f5034b1` (Decisions section records
U1–U5 all accepted as recommended; diagrams approved). The branch has since moved to `09c067125` on
two Stage-0 probe-card commits that touch neither `plan-stage2.md` nor this file, so the check below
holds for the current tip too.

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1 (cold start → "briefing ready", once, a few minutes in) | 6 | met |
| E2 (MI questions → "mission questions, commander" once, console reachable) | 2, 6 | met |
| E3 (restart of unchanged mission: no re-read, no re-ask, existing reading stands) | 1 (key), 2 (per-key store/run), 5–6 | met |
| E4 (edited mission re-read at next cold start) | 1 (hash key changes on edit, U1) | met |
| E5 (hot start: no reading, no questions, no announcement) | 5–6 | met, narrowed — route is still loaded on a hot/air start (Q2, decision table); "reading" in E5 reads as the full MI run, which stays skipped. Not a contradiction: Q2 is the user's own later answer to Finding 7, asked precisely because E5 and E11 pulled against each other. |
| E6 (never holds/uses/announces another mission's reading, old one gone at start) | Co-moving Fields row 1, Stages 5–6 | met — reset clears `mission_reading`/`mission_phase_tracker` at every mission start before any new result can land, closing Finding 1 (hot start, MI failure, restart-onto-different-mission all go through the same reset). |
| E7 (failure → "unable" once, early, reason in a word or two) | 2 (closed failure-reason set), 6 (`MI_UNREACHABLE_GIVE_UP_S`, "Unable briefing.") | met, narrowed — the spoken line is fixed ("Unable briefing."); the reason goes to the log, not into the spoken line, per the user's own Q3 answer ("reason to the log only" — decision table). E7's "reason in a word or two" was `(derived)` from the project's "say again vs unable" rule, not a numbered user answer, so Q3 is the controlling source. |
| E8 (images arrive intact, kept with the reading) | 1 (store), U5 | met — whole `.miz` kept beside the reading; nothing extracted or sent onward, exactly U5's accepted scope. |
| E9 (no author-only knowledge via the new path) | 1, 2 (invariants) | met — route read and full run both go through `filter_crew_available`/`threat_signals`, the same front door as the CLI. |
| E10 (model work on the ground; never costs voice/brain in flight) | 6 (Q4: finish-without-answers at lift-off edge; reading/model work may complete in flight) | met, narrowed — E10's own standing rule carries an exception "or with the player's permission"; Q4 is exactly that permission, asked and given for this feature. The unresolved part is performance, not alignment: the plan's own Risks section flags the Ollama-swap-in-flight question as unmeasured, not designed around. See Finding A below. |
| E11 (waypoints: numbered reference points from the MI route only, never next-waypoint tracking) | 1 (route_read.py, WP0 = mission start location, running number — Q7/Q8), deferred → `[[BL-B143]]` for the "waypoint N" read path | met for the data; the read path is correctly deferred — `BL-B143.md`'s 2026-12-04 entry already names this exact remaining content ("BL-15 should include bringing the data... BL-B143 keeps the read path and its consumers"), so the deferral has a tracked, confirmed home. |

### Findings

1. **Model-swap-in-flight risk stays open, disclosed but unmeasured** — lens: Sane values, always /
   The envelope.
   - Assumption: Q4's permission to let a run finish in flight is safe because it only costs time,
     not controllability.
   - In the sim: MI's `inkling-2-mini` and the brain's `qwen3:4b` share one Ollama; if finishing a run
     in flight forces a model swap, the brain's own replies could slow during that window — in flight,
     not on the ground, which is exactly the case root `CLAUDE.md`'s standing rule singles out.
   - The pilot would see: Petrovich slower to answer or act for whatever time the swap takes, with no
     warning that it is happening.
   - Grounded in: the plan's own Risks section ("same swap question... not designed around"; "Measure
     on the first live run").
   - Suggests: measuring this on Stage 0/6's first live run, as the plan already says, before treating
     Q4's permission as settled for the swap case specifically (Q4 was asked about *waiting*, not
     about *brain responsiveness while it finishes*). Not a blocker — the plan already names the
     measurement step; flagging so it is not lost once Stage 6 ships.

2. **Open assumptions were settled the way the goal check asked for, with one still pending its own
   named probe** — lens: Verify state, not the account of it.
   - Eight of nine open assumptions are settled serving the why (hash key not timestamp, reset-before-
     load, one run per key, mission-file start type, Mac terminal console, status-notice gating,
     readings dir outside git, image-crew-knowledge boundary written down).
   - The ninth — "which file is the mission" — is correctly left open and named: the plan's Risks
     section states "Stage 0's answers (U1's final form, file preference) — probe, not assumption,"
     and U1's text keeps option B as the explicit fallback if Stage 0 falsifies the temp-copy-matches-
     original assumption. This is the plan tracking its own open question, not silence.

### Questions for the user

- None new. Q1–Q11 from the goal check are each answered in the plan's decision table and traced
  above; the one item worth a look before Stage 6 ships is Finding 1's measurement (not a decision —
  a data point the plan already commits to taking).

## Plan check (probe amendment) — 2026-12-05

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the Mission
Interpreter and Petrovich simulate crew cognition for the simulated Mi-24P. Nothing here controls
real hardware.

Checked against `plans/bl15-mission-start/plan-stage2.md` at `887fd228` (header block "Amended
2026-12-04, later the same day", "The reuse key (U1) — REVISED", "Cold start (U2)"'s added
paragraph, Stage 0 marked DONE, Stage 2's `PUT` revision, Stage 4's rewrite, and the two new Risks
lines) against `plans/bl15-mission-start/alignment-stage2.md`'s own goal check (E1–E11, this file,
above) and `aircraft-layer/research/2026-12-04-mission-file-at-mission-start.md`'s "Probe results
(2026-12-04)" section.

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1 (cold start → "briefing ready", once, a few minutes in) | 6 | met — unaffected; the amendment changes which file supplies content/key, not the timing or the line. |
| E3 (restart of unchanged mission: no re-read, no re-ask) | 1, 4 (revised) | met, more soundly than before — the key is now a hash over the **original's own, untouched** bytes (never re-serialised), so an unedited mission hashes identically on every restart; the earlier plan check's Finding 2 worry (hashing a re-serialised file that can drift even when unchanged) is the exact thing this revision removes. |
| E4 (edited mission re-read at next cold start) | 1, 4 (revised) | met — an edit to the original changes its own bytes, hence its hash, regardless of what DCS's temp copy normalises. |
| E5 (hot start: no reading, no questions, no announcement; route still loaded, Q2) | 4 (revised), 5–6 | met — U2's start-kind read now comes from the **temp copy**, i.e. what DCS actually flies from, which is the fix the probe forced: before the probe, U2 read the original, and probe case 3 shows the original and the temp copy can disagree on cold/hot/air (`Turning Point` vs `TakeOff`). Reading the temp copy removes that mismatch for every case the plan covers. |
| E6 (never holds/uses/announces another mission's reading) | Stage 1 (unaffected) | met — the plan states plainly that Stage 1's route read, store and tests are unaffected by the probe amendment; the reset mechanism this expectation depends on is untouched. |
| E7 (failure → "unable" once, early) | 4 (revised fallback) | met — the new fallback (key from the temp copy's own entries when the original's path is missing/unreadable/non-zip) is a *degraded-but-working* path, not a failure: no "unable" fires for it, correctly, since content is still readable. A failure ("unable") still requires both files to be unusable, same closed set as before. |
| E8 (images arrive intact, kept with the reading) | 1, 4 | met — probe finding 5 confirms image/kneeboard entry counts are equal between original and temp copy in every pair; reading images from the temp copy (as content now is) loses nothing E8 promises. |
| E9 (no author-only knowledge via the new path) | 1, 2 (filter, unaffected) | met — the amendment changes which file supplies bytes, not the filter pipeline downstream of it. |
| E10 (model work on the ground; never costs voice/brain in flight) | 6 (unaffected) | met, same narrowing as the prior check (Finding 1 there still stands, untouched by this amendment). |
| E11 (waypoints: WP0 = mission start location, running number, from the MI route only) | 1, 4 (content now from temp copy) | met — the route is read from the file DCS actually flies (the temp copy), which is the more faithful source for "where the aircraft actually starts" than the original would have been; U2's cold-start table and the route read use the same file consistently, so no cross-file mismatch between "is this cold" and "where is WP0". |

### Findings

1. **The one disagreement the probe found and excluded (a carrier hot start) is handled correctly by
   construction, not by a special case — worth saying once, not left implicit.** Lens: Sane values,
   always / The envelope.
   - Assumption: excluding "carrier/ship starts" from design means the plan doesn't need to reason
     about them.
   - In the sim: probe case 3's original said `Turning Point` (air start by U2's table) while its temp
     copy said `TakeOff` (hot start) for the same carrier mission. Reading U2 from the temp copy (the
     fix this amendment makes) classifies it as hot — correctly, since a carrier-deck start is never
     cold in DCS and the temp copy is what's actually flown. The plan's "not designed for" framing
     reads as if the case is unhandled; it is in fact handled the same way every other start is, and
     correctly, purely because the amendment reads from the temp copy.
   - The pilot would see: nothing different from any other hot start — silent route load, no run, no
     questions.
   - Grounded in: probe table row 3; "Cold start (U2)" section's own text ("in every ground and air
     start probed, the original and the temp copy agree... so this only matters for the excluded
     case").
   - Suggests: no design change. One line in Risks ("the excluded case is in fact classified correctly
     by the temp-copy read; 'out of scope' means 'not specifically tested', not 'mishandled'") would
     close the gap between what the plan says and what it does, for whoever reads Risks without
     re-deriving this from the probe table.

2. **Mission Editor "Fly" stays unprobed, and the plan does not say why that's acceptable, though the
   answer already exists.** Lens: Verify state, not the account of it / Non-obvious case.
   - Assumption (implicit): the probe's five cases (mission menu, restart, hot start, campaign, air
     start) cover the paths this plan needs to work for.
   - In the sim: the probe table's own footnote says "Mission Editor 'Fly' was not flown"; the earlier
     research note's finding 2 raised, unresolved, that an ME "Fly" launch might be the one session
     where `getMissionFilename()`-adjacent logging named the temp copy instead of the original ("What
     made 2026-09-26 11:44 different ... is not knowable from the log"). If an ME "Fly" start ever did
     return the temp copy as `mission_path`, the key would hash the temp copy under the "original"
     label — still functional (the fallback path exists for exactly this shape), but untested for that
     trigger specifically.
   - Grounded in: this is **already answered**, just not cross-referenced here — the plan's own
     decision table records Q11's answer: *"missions started from the mission menu; hidden own group
     not planned for | user, Q11, Q9"*. The user does not start test missions from ME "Fly".
   - The pilot would see: nothing, in practice — this is a documentation gap, not a behavioural one.
   - Suggests: one line in Risks ("ME 'Fly' stays unprobed; Q11 confirms it isn't the user's start
     path, so this is accepted as untested rather than resolved") would make the plan's own Risks
     section match what the decision table already settled, instead of a reader having to find Q11's
     answer to know the gap is closed on purpose.

Both findings are documentation gaps in the plan's own Risks section, not gaps in the design or a
contradiction of any expectation — nothing here changes the verdict.

### Questions for the user

- None. The two findings above are one-line additions the main loop can make to the plan's Risks
  section without asking; nothing here needs a judgment call.
