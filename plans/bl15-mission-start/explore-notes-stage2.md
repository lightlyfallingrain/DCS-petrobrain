# BL-15 Stage 2 — explore notes (briefing at mission start)

`/explore` conversation with the user, 2026-10-19. The user's answers are the specification; quoted
verbatim where the wording carries the reasoning.

## Known before the conversation

- Mission Interpreter wall-clock, measured 2026-09-24 (`docs/acceptance/2026-09-24-mission-interpreter-sortie.md`):
  1:12 with `qwen3:14b` resident, 3:19 cold, 2:28 warm-ish.
- MI-5 asks the player questions partway through, on stdin (`player_intent.main`), today at a Mac
  terminal.
- Nothing in flight reads mission phase (`[[BL-W19]]`, deferred to the brain).

## Decisions

1. **Cold start only.** *"usually cold. This is the case for MI. If not cold start, skip MI phase."*
   A hot or airborne start gets Stage 1's reset and theatre, and no briefing.
2. **"Briefing ready" leads to a walk-through.** *"Go through it to verify both crew knows the
   mission."* The point is shared knowledge between the two crew members, not Petrovich silently
   holding the interpretation.
3. **MI's questions go to the pilot — phased.**
   - Now: *"Petrovich says aloud "mission questions, commander", then player goes to console to look
     at them and type in answers."*
   - **Deferred:** *"use speech (TTS and STT) to answer them."*
4. **Cache invalidation by timestamp.** *"I typically don't. I edit test mission, usually I don't
   create my own missions. For simplicity, if mission file timestamp is newer than cached MI file
   timestamp, regenerate."* Not a content hash — the user chose the simple rule knowingly.

## Second round (2026-10-19)

Shown a mock walk-through (task → route → threats → "Questions?") before answering.

5. **The walk-through stops after every sentence.** *"In cockpit, I'd want a stop after each sentence
   so that I can correct information id needed."*
   - Pilot: *"copy"* → *"good as it is, next line"*.
   - Pilot: *"<quesions, correction>"* → *"process, modify, read modified line"*.
6. **Content and order.** *"order: task, route, threats, allied flights, weapons, fuel, questions"*.
   New over the mock:
   - *"weapon loadout is needed: types and quantity"*
   - *"fuel on board and approximate operating time"*
   - *"allied flight related to our task"*
7. **Pilot chooses when.** *"my choice of timing, "Petrovich, briefing" / "ready for briefing" /
   "do briefing""*. "Briefing ready" is a notice, not the start of the briefing.
8. **Cold start = engines off on the ground** (at mission start).
9. **Questions console: wherever MI runs.** *"wherever the MI is running is fine for now. The console
   solution is meant to be temporary."*

## Third round (2026-10-19)

10. **Briefing ships in two steps — approved.** First step: fixed responses ("copy" and a few
    others). Second step: free-text corrections, which need the brain (free speech → modify the
    interpretation). User: *"Briefig in two steps approved."*
11. **Corrections cannot be specified ahead of a real scenario.** *"I can't really tell without
    exploring a real scenario. It will have to be iterated. Most likely position changes or where
    enemy is expected to be."* So: design the correction path to be iterated on from flight
    feedback, not to a fixed grammar.
12. **Loadout and fuel: read from the aircraft**, not from the mission file — the pilot may rearm
    or refuel on the ramp before the briefing.
13. **Allied units: the ones related to our task, not a roll-call.** *"At least those from mission
    file briefing section. But more usefull than "two ka-50's in the air" would be friendfly flight
    (or ground units) that are related to own target/mission. Units that I need to escort or that
    are ecorting me. SEAD flights that clear a path for us. Ground units moving to attack targets
    and I'm expected to CAS. Known enemy moving in and friendlies defending and my task is to help
    defence. Such things."*

    Constraint this puts on the Mission Interpreter: deciding which friendly units *relate to our
    task* is interpretation (the model's job), but the candidates must still pass MI's
    author-only-knowledge filter — a friendly group the crew could not know about (hidden, late
    activation, scripted) must not be briefed, however relevant.

## Status

**Stage 2 deferred as a whole, explore finished** — user, 2026-10-19: *"Defer MI stage of mission
startup actions as a whole for now, but let's finish the explore."* These notes are the
specification to plan from when it is picked up.

## Picked up again, 2026-12-04

Asked to look at it by the user while BL-B154 waits for a flight: *"can we take a look at the mission interpreter and
having it automatically read the mission file when a mission starts. (restarting same mission to be ignored, the file
is read already)"*. Main loop's summary of what was known, then three questions: (1) how the mission file gets from
the Windows box to the Mac (the start Hook sends it, or a shared folder); (2) ship the X-T29 phase 1 (body-layer picks
up an MI output file from a folder) on its own first, or the whole chain; (3) stop at "briefing ready", with the
spoken walk-through later. Answers, verbatim:

> Q1 - send file over HTTP. Note that there may be relevant images in the mission briefing.
> Q2 - there's really no existing files to pick up, so let's do the whole chain
> Q3 - stop at briefing ready. How to do the briefing is it's own task and exploration.

So: the `.miz` travels from the DCS box to the Mac over HTTP (no shared folder); briefing images inside it may matter
and must not be dropped on the way; the whole chain is built at once (mission start -> file -> cache check -> MI run ->
body-layer picks the result up -> "briefing ready"); the walk-through (decisions 5 to 13 above) is a separate task
with its own explore. Decisions 1 (cold start only), 4 (timestamp cache) and 9 (questions at MI's console) stand.
Restarting the same mission does not re-run MI (decision 4 covers it: the cached reading is current).

Added the same day:

> BL-15 is a good time to make sure we get the waypoints into Petrobrain. There may be a separate backlog item about that.

The item is `[[BL-B143]]` (deferred 2026-11-29, "Not yet"): the mission waypoints by number, as fixed reference points;
source the MI route only; Petrovich never tracks which waypoint is next.

## Goal-check answers (user, verbatim, 2026-12-04)

Answers to the goal check's questions (`alignment-stage2.md`), as the main loop put them: Q1 say "briefing ready"
again after a restart of the same mission; Q2 on a hot or air start still load the waypoints, no briefing or questions;
Q3 on MI failure say "unable briefing" with a short reason once; Q4 lift-off while MI runs or waits: finish and announce
when nothing else is being said; Q5 unanswered console questions: finish without them at lift-off; Q6 "Petrovich,
briefing" before the walk-through exists gets "unable"; Q7 waypoint numbering; Q8 route only, or "waypoint N" by name
now; Q9 missions hiding the player's own group; Q10 which images matter; Q11 how test missions are started.

> BL-B143 - let it handle what is *done* with waypoints. BL-15 should include bringing the data from the mission file
> so BL-B143 has the waypoints to do something with.
>
> Q1 - yes
> Q2 - yes
> Q3 - yes. Log reason, no need to say it.
> Q4 - as recommended
> Q5 - yes
> Q6 - yes
> Q7 - let's use mission start location (take off usually) as WP0. Then it's a running number. Ignore what F10 map says.
> Q8 - waypoint data only, leave referencing them to BL-B143
> Q9 - unknown, unlikely. Do not plan for that, ignore.
> Q10 - map, possibly kneeboard pages. Prepare support for sending over the images, but let's not send them yet. Defer
> image stuff in briefing.
> Q11 - mission menu.

So: BL-15 brings the route data in, per mission, cleared at every start; what is *done* with waypoints stays
`[[BL-B143]]`'s. Waypoint 0 is the mission start location (usually the take-off point), then a running number; the
F10 map's numbering is ignored. On MI failure "unable briefing" is said without the reason, which goes to the log.
Missions are started from the mission menu (not the Mission Editor's "Fly"). Hidden own group: not planned for. Images:
the briefing map and possibly kneeboard pages matter; build the support for sending them, but do not send them yet;
images in the briefing are deferred.
