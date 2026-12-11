# BL-20 Use marks — alignment

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here touches
real hardware.

## Goal check — 2026-12-11

**Verdict:** CONCERNS. The goal makes sense and the explore answers settle most of it. Four obvious
fillings would each break a named expectation without anyone noticing:

| obvious filling | what the pilot gets | breaks |
|---|---|---|
| "scan mark" reuses today's sector-scan task | a scan that never finishes, so he never goes back to what he was doing | E3 |
| "complete" means sweeps counted, whatever the terrain hid | "mark 5 clear" with half the circle behind a ridge | E4 |
| "fly to mark" sets one heading when the command is given | the aircraft drifts past the mark in any wind | E8 |
| the steering keeps aiming at the mark after passing it | the aircraft turns hard back, unasked, and orbits | E9 |

### Why

**Scan mark.** The pilot has worked out that a *place* matters, from the briefing or the chart, and
wants to know what is there before he commits to it. Today he can only point Petrovich at a
direction, and that direction swings with the nose. A mark stays put while he manoeuvres. The watch
afterwards serves the second half: having looked once, he wants to be told if that answer changes,
without asking again.

**Fly to mark.** When Petrovich has the controls, the player's attention is elsewhere (the sight, the
chart). He wants to hand over "get us there" instead of working out a heading and correcting it.

Both follow the user's BL-19 reason: marks let him *"zero in on a location that's somehow
important, by chaining steps."*

### Settled (user, do not reopen)

- Circle, radius 1 km by default and tunable, or spoken. Attention at once; scan until complete; back
  to the previous state; mark stays watched and is revisited periodically.
- "Unable, beyond range" means any of: beyond the 9K113's range or limits; beyond the Petrobrain
  player bubble (10 km from ownship, with the 9K113's existing directional exemption); hidden by
  terrain.
- "Fly to mark": heading only, over the mark. What comes after is later work.
- Two separate commands, and both can run together.
- Marks are x/z with no altitude, and grid north is used throughout (BL-19).
- No controls: "Unable, not flying." Every flight command already answers this way.

### Player expectations

`(derived)` marks an expectation that comes from physics, an earlier command's settled behaviour or
my own reasoning. It is a question, not a contract, until the user confirms it.

**Scan mark**

- **E1** — "Scan mark 5" turns Petrovich's search to the ground around mark 5 at once, whatever he
  was scanning. The circle stays on the ground there while the aircraft turns and moves.
- **E2** — If the mark is out of reach by the settled definition, he says "unable, beyond range" at
  once and carries on with what he was doing. No such mark: "unable, no mark 5".
- **E3** — The scan ends by itself, and he returns to his previous scan without being told.
- **E4** — When it ends he says what it produced: contacts reported as usual, or "mark 5 clear".
  "Clear" is only said of ground he could actually see. *(derived: "look" says "<where> clear" after
  two sweeps. The honesty condition follows from the bounded-knowledge rule.)*
- **E5** — Finding something does not end the scan. He reports it and finishes the circle.
  *(derived: the user's answer for "look" was "report, then go back to scanning".)*
- **E6** — Afterwards he looks back at the mark from time to time. The pilot hears something only
  when there is something new, never "mark 5 clear" repeated. *(derived)*
- **E7** — If the pilot turns away or flies out of reach, the watch goes quiet and picks up again
  when the mark is back in reach. Petrovich does not say "unable" for a revisit nobody asked for.
  *(derived)*

**Fly to mark**

- **E8** — With Petrovich flying, "fly to mark 6" makes him turn the short way and pass over mark 6,
  in wind too. Height and speed stay as they were, and can still be changed by voice on the way.
  *(the wind and the short way are derived)*
- **E9** — After passing over the mark he keeps flying straight on, under control, until told
  otherwise. He does not turn back or circle. *(derived: the least surprising reading of "TBD")*
- **E10** — Any new heading or turn command, "level off", or "I have controls" ends the flight to the
  mark. Taking a new height or speed does not. *(derived: latest command wins today)*
- **E11** — Flying to a mark neither starts nor stops a scan, and the other way round.

### Open assumptions

**Scan mark**

- **What the circle is made of.** Serves the why: the terrain at each place in the circle. Would not:
  sea level or ownship height. Marks carry no altitude, so some height has to be supplied, and in hill
  country the sight would otherwise search the wrong ground. This is calibration case 2 again.
- **What "complete" covers.** Serves: the part of the circle visible from here, swept the same number
  of times as "look" (two, already tunable). Would not: a fixed time, or a sweep count that ignores
  hidden ground. If turning away interrupts it, the scan is not complete and "clear" must not be said.
- **A circle partly in reach** (the centre behind a crest, or at 10.3 km with the near edge at
  9.3 km). Serves: scan the part he can see. Would not: judging by the centre point alone. Refusing
  when *nothing* in the circle can be seen fits the settled answer either way.
- **Which optic.** Serves: "scan" lets Petrovich choose, as the user settled for BL-B89 (*"scan" can
  use 9K113, free to decide*; "look" is the explicit 9K113 request). Would not: needing OBSERV on
  before any mark can be scanned, or Petrovich switching it on himself, which is the pilot's command.
- **What the watch covers.** Serves: the place. An existing "watch" *area* also makes every contact
  inside it a watched contact, with motion, range and engagement callouts. Scans were once fixed for
  doing exactly that unasked, so this has to be a choice (question 4).
- **How long a revisit takes.** Serves: one short look, inside the same glass time watched contacts
  share. Would not: the full two-sweep scan each time, which leaves the pilot's front unwatched.
- **What the previous state is.** Serves: the commanded scan that was running, or free scan if none.
  If that scan was itself a mark scan, two marks asked for quickly should not bounce back to the
  first unfinished one.
- **During an attack run.** Serves: "unable, attack run", as "look" already answers, and revisits
  pause. The user: *"during attack run, keep the sight on the attack runs target."*
- **Ending the watch.** Serves: "cancel watch" ends it, as it does for contacts. Would not: a mark
  watch that only ends with the mission.
- **The spoken radius.** Serves: a sane ceiling. "Radius 50 kilometers" is either a mishearing or
  not a useful search.
- **The readback.** "Mark 5" is already what he says when he *makes* a mark. Serves: "scanning mark
  5". Would not: plain "mark 5", which sounds as if a new mark was set.

**Fly to mark**

- **What counts as over the mark.** Serves: the closest pass, so the steering lets go there. Would
  not: requiring an exact hit, which a moving helicopter may never achieve.
- **A mark too close to turn onto** (300 m off the beam at 200 km/h). Serves: one turn towards it,
  then E9 at the closest pass. Would not: circling it forever inside his own turn radius.
- **How far away a mark may be.** Serves: no limit. "Beyond range" is about seeing, not flying.
- **What he says.** Serves: short, and tells the pilot that the turn is coming and which way. The
  existing heading command answers "Heading 0 4 5." Would not: a heading readback at each small
  correction on the way.

### Findings

1. **A sector scan has no end, and this command needs one.** Lens: purpose.
   - Assumption: "scan mark" is one more scan command, so it uses the scan task.
   - In the sim: that task is a standing mode by design (`belief/tasks.py`). Finding something or
     timing out does not end it; only a cancel or a newer scan does.
   - The pilot would see: Petrovich stuck on mark 5, with nobody watching ahead.
   - Grounded in: the user's *"scanned until scan is complete. Then scan goes back to previous
     state"*.
   - Suggests: the behaviour of BL-B89's bounded "look" (two sweeps, report or "clear", resume) is
     the one the user described, with Petrovich free to choose the optic.
2. **"Clear" must not cover ground he could not see.** Lens: bounded knowledge.
   - Vignette: mark 5 is a village on the far side of a low ridge, 5 km ahead at 80 m AGL. The near
     half of the circle is visible. He sweeps twice, sees nothing and says "mark 5 clear". The pilot
     crosses the ridge into what was in the other half.
   - Grounded in: the no-omniscience invariant. Terrain hiding has to come from DCS's own line of
     sight, because world-model line of sight is testing-only (2026-10-05 direction, BL-11 Stage 4).
     DCS's answer covers terrain only, so woods and towns still hide things; the expected-area check
     already treats those as "cannot look".
   - Suggests: say "clear" only when he saw the circle, and something different when he saw part of
     it (question 2).
3. **One heading, set once, misses the mark.** Lens: world truth.
   - In the sim *(my own arithmetic)*: at 200 km/h, a mark 10 km away takes 3 minutes, and a 10 m/s
     crosswind moves the aircraft about 1.8 km in that time.
   - The pilot would see: Petrovich confidently flying past the place.
   - Suggests: the heading goal follows the mark until the overflight. That is still heading only and
     leaves the flight law alone, as the explore notes require.
4. **Aiming at a point you have just passed means turning round.** Lens: the non-obvious case.
   - At the overflight the direction to the mark swings 180°, so a goal that still follows it commands
     a hard turn back, low and unasked. "After the overflight: TBD" does not mean nothing happens; the
     aircraft will do something on the first flight.
   - Suggests: the plan states E9 as the interim behaviour, and the user confirms it (question 6).
5. **The settled "beyond range" also refuses places that are close.** Lens: the envelope.
   - In this project's sight model the 9K113 reaches 60° either side of the nose and 15° down. So a
     mark 2 km off at 3 o'clock is outside its limits, and so is one 1.5 km ahead from 500 m AGL.
     Petrovich could search both by eye.
   - The pilot would hear: "unable, beyond range" about a place he can see out of the window.
   - Not a challenge to the definition. It asks whether that reply was meant for near marks too
     (question 1).
6. **The two commands mostly belong to different seats.** Lens: whose job.
   - Petrovich works the seat the player is not in. With the player on the 9K113 in the front,
     Petrovich flies from the back: "fly to mark" is at its most useful, and "scan mark" has no 9K113
     behind it. Both together, with the sight, needs the player in the pilot seat and Petrovich
     flying on the axes.
   - Suggests: the plan says what "scan mark" does when the player has the sight (question 5), and
     the flight card names the seat for each item.

### Questions for the user

1. Mark 5 is 2 km away at your 3 o'clock, easy to see by eye but outside what the 9K113 can reach.
   Does Petrovich search it by eye, or say "unable, beyond range"? *(Recommend: by eye, since "scan"
   leaves the optic to him.)*
2. Half the circle is behind a ridge and he finds nothing in the half he can see. What does he say:
   "mark 5 clear", "mark 5, partly hidden", or something else?
3. You turn away, or fly out of reach, while mark 5 is watched. Does he quietly pick it up again when
   it comes back in reach, or should he tell you he has lost sight of it? *(Recommend: quietly.)*
4. He finds two tanks at mark 5. Do you then want running updates on them, as with "watch", or only
   to hear when something new appears at the mark?
5. You are in the front seat on the 9K113 and say "scan mark 5". Should he search it by eye from the
   back seat, or say "unable"?
6. After flying over mark 6, does he continue straight on the same heading until you say otherwise,
   and does he call the overflight ("over mark 6")? *(Recommend: yes to both.)*
7. You have the controls and say "fly to mark 6". Is "unable, not flying" enough, or would you rather
   hear where it is ("mark 6, 2 o'clock, 4 kilometers")?
8. Can several marks be watched at once, or does scanning a new mark replace the last one?

### Answers (user, 2026-12-11)

The eight questions were put to the user as a table, each with a suggested answer and "reply only
where you disagree". User, verbatim: *"approved"*. So every suggestion below is settled:

1. **A mark his eyes can reach but the 9K113 cannot** (the asked case: 2 km at 3 o'clock, outside
   the sight's 60° side limit) is searched by eye. "Unable, beyond range" only when neither his
   eyes nor the sight can reach it. This refines Q-R; it does not replace it.
2. **Part of the circle hidden, visible part empty:** "Mark 5 partly hidden, nothing seen." Plain
   "clear" only when he could see the ground he is calling clear.
3. **Mark out of reach while watched:** he goes quiet and picks it up again when it is back in
   reach. No unprompted "unable".
4. **Contacts found at the mark:** reported once, then he speaks only when something new appears.
   No running updates as with "watch"; a watched mark must not turn its contacts into watched ones.
5. **Player in the front seat on the 9K113:** Petrovich searches by eye from the back seat.
6. **Overflying the mark:** he says "over mark 6" and keeps flying straight on. Anything else after
   the overflight stays "TBD and later".
7. **"Fly to mark" without the controls:** "Unable, not flying", as other flying commands.
8. **Several marks can be watched at once**; "cancel watch" ends them.

The four concerns were reported to the user in the same message as things the plan will avoid:
a bounded scan that ends by itself and resumes the previous scan (build on "look", not the
sector-scan task); "clear" only for ground he could see; a heading goal that follows the mark;
and no aiming back at the mark once it is passed.

## Plan check — 2026-12-11

**Verdict:** CONCERNS. The four named concerns from the goal check are each explicitly addressed
by name in the plan (table below), and every settled answer and Amendment 1 item traces to a
Decision. Two narrow points are worth the user's word before Implementer, neither large enough to
call the plan misaligned.

| expectation | stage | status |
|---|---|---|
| E1 — scan mark at once, circle stays on the ground as aircraft moves | D1 (wedge recomputed every poll from live ownship position); Stage 3 | met |
| E2 — "unable, beyond range" / "unable, no mark N" at once, carries on | D2 (reach check); Amendment 1 (no-mark wording); Stage 3 tests | met, see Finding 2 on the terrain clause |
| E3 — scan ends by itself, resumes previous scan unprompted | Finding 1 → D1/Stage 3 ("resumes previous state on completion exactly like look") | met |
| E4 — reports what it found: contacts, or "mark N clear"; "clear" only for ground seen | D4 (probe tri-state → clear / partly hidden); Amendment 1 wording | met for the honesty condition, see Finding 1 on the ordering |
| E5 — a found contact does not end the scan; reports, then finishes the circle | diagram (`found contact → report once, keep sweeping → …`) | met |
| E6 — revisit speaks only on something new, never repeats "mark N clear" | D7 (`reported_contact_ids`; revisit's own speech branch has no clear/partly-hidden wording) | met |
| E7 — watch goes quiet when out of reach, resumes quietly, never an unprompted "unable" | D6 ("skipped silently… quietly reattempted next cycle, no 'unable'") | met |
| E8 — turns the short way, compensates wind, holds height/speed, still voice-changeable | D8 (deadband re-issue, `test_fly_to_mark_compensates_drift_before_overflight`, `test_fly_to_mark_turns_short_way`); heading-only by construction | met |
| E9 — after overflight, holds straight on, under control, no turn-back or orbit | Finding 4 → D8 ("declares CPA… speaks 'over mark N' once, clears the goal, and issues no further heading") | met |
| E10 — new heading/turn/level-off/"I have controls" ends it; new height/speed does not | Co-moving Fields table (every rule-facing heading/turn/level-off method and both handover paths clear `mark_flight_goal`; no height/speed setter appears in that list) | met, lightly tested — see note below |
| E11 — scan and fly-to-mark neither start nor stop one another | Stage 6 test (`test_scan_and_fly_to_mark_run_together`); explore notes Q6 ("possible, but as different commands") | met |

### Findings

1. **"Mark N clear" is not suppressed by an earlier contact report in the same scan.** Lens: the
   pilot would see.
   - E4 reads as an "or": contacts reported, **or** "mark 5 clear" — the natural cockpit reading
     is that "clear" means nothing was found.
   - In the sim: the plan's own diagram allows both — `found contact → report once, keep
     sweeping → … → fully visible → "mark N clear"` has no branch that skips the clear/partly-
     hidden line once a contact has already been reported this scan. D4's wording rule is a pure
     function of the probe tri-state, not of whether a contact was found.
   - Grounded in: this is inherited, not introduced — `optic_policy._advance_bounded_look`
     (`body-layer/src/belief/optic_policy.py:2483-2494`) sets `point_clear_label` unconditionally
     on reaching `POINT_SWEEP_COUNT`, regardless of a contact found mid-sweep; today's "look"
     already says "<where> clear" after reporting a contact there. The field's own docstring says
     "nothing found," but nothing in the code enforces that reading.
   - Suggests: since the plan explicitly mirrors "look" (D3), this will carry over unchanged
     unless flagged. Worth one line from the user, since "mark N clear" right after "tank, mark
     5" is the kind of sentence a pilot would ask "wait, which is it?" about.

2. **The Settled "hidden by terrain" cause of "unable, beyond range" is folded into the scan
   itself, not checked before starting one.** Lens: the envelope.
   - `alignment.md`'s Settled section names terrain-hiding as one of three causes of "unable,
     beyond range," alongside range/limits and the player bubble — all three answered as co-equal
     in the same sentence (Q-R, explore-notes).
   - In the plan: D2's `reach()` — the gate that actually produces "unable, beyond range" — checks
     only geometry (eye range, sight envelope/bubble/cone). Terrain visibility is only ever
     discovered afterwards, by D4's probe sampling during the scan, and even a circle **fully**
     hidden by terrain comes out as "mark N partly hidden, nothing seen" (D4: "any `False` →
     partly hidden," no separate wording for all-hidden), never "unable, beyond range."
   - This is the plan's own resolution of an open assumption the goal check explicitly flagged
     ("A circle partly in reach… scan the part he can see. Would not: judging by the centre point
     alone") — and it is arguably the better behaviour: attempting the scan and reporting
     honestly beats refusing a place the pilot can plainly see on the map because the centre
     happens to be behind a ridge. But D2 does not say, the way it does for Q1, that this refines
     the Settled "hidden by terrain" clause — it is silent on the point rather than stating the
     departure.
   - Suggests: one line from the user confirming this reading — a terrain-hidden mark is always
     attempted and reported ("clear" / "partly hidden"), never refused up front with "unable,
     beyond range" regardless of how completely it is hidden.

### Questions for the user

1. If a tank is found and reported mid-scan, and the rest of the circle turns out fully visible,
   should Petrovich still say "mark 5 clear" afterwards, or only when nothing was found at all?
   *(Today's "look" already does this; carrying it into "scan mark" unchanged is the default
   unless you say otherwise.)*
2. A mark that is entirely behind a ridge — never visible for a single probe — comes back as
   "mark 5 partly hidden, nothing seen," the same wording as half-hidden, never "unable, beyond
   range." Is that the behaviour you want for a fully-hidden mark, or should "unable, beyond
   range" still apply when nothing in the circle can be seen?
