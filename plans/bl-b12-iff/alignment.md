# BL-B12 — Coalition/IFF: behaviour alignment

## Goal check — 2026-12-16

**Verdict:** CONCERNS

Three assumptions, filled the obvious way, would each break an expectation the user set: the
border-only area rule taken literally (E2, finding 1), one verdict per perceived contact where
both sides stand close together (E4, finding 2), and a pilot's own identification overwritten by
the next inference (E7, finding 3). Each has a recommended filling; Q1–Q3 confirm them.

### Why

When Petrovich calls a contact, the pilot has to decide straight away: attack it, avoid it, or
leave it alone. That decision turns on whose side it is, and the pilot should not have to work it
out from the map and the briefing while flying low. Asked why once more: the goal is not a label
on every report. It is that **the pilot never mistakes an enemy for something safe** (*"missed
enemy is more dangerous"*), and that he gets a best guess with its grounds instead of a blank. A
real front-seater gives exactly that: a judgement that firms up and gets corrected out loud.

### Player expectations

User's words unless marked `(derived)`. Sources: `plans/bl-b12-iff/explore-notes.md` (rounds
1–3), `docs/acceptance/2026-11-16-br2-brain-sortie-feedback.md`, `body-layer/ROADMAP/BL-B12.md`.

- **E1** — Before take-off the pilot sees the friendly, enemy and (if any) neutral areas on the
  brief page map, and can correct them. Petrovich then works from the corrected picture (round 3,
  E).
- **E2** — If Petrovich cannot judge a contact yet, his first call still says which area it is in,
  whenever the pilot would not already know that. Example: *"Vehicles, 2 o'clock, 6 km, enemy
  area"* (round 2, C). It is said near a border, about 2 km or less (tunable), and not when it is
  redundant (round 3, G). He never says "unknown" (round 1, Q2).
- **E3** — Petrovich gives a verdict (friendly, enemy or neutral) once something about the unit
  itself supports it. In order of strength: a briefed position; a type only one side fields;
  armour moving deeper into one side's area (round 1, Q1; round 2, C). Being inside an area gives
  the area, not a verdict (round 2, C).
- **E4** — A seen unit is called friendly only when a source says so (2026-11-16). When the cues
  are weak or pull both ways, he leans to enemy (*"better to be careful, missed enemy is more
  dangerous"*, round 1, Q2).
- **E5** — An enemy that is an active danger is called **hostile**: air defence within reach of
  us, fighters, or ground units firing at us or at friendlies (round 1, Q3). This ships with this
  item (round 3, F).
- **E6** — When what he learns changes the verdict, Petrovich says so (round 1, Q4).
- **E7** — The pilot can set a verdict by voice, wording roughly *"set identification, <what>
  <where> is friendly/enemy/neutral"*. Petrovich acknowledges it and goes by it (round 1, Q4).
- **E8** — In a mission with a neutral side, a neutral contact is called neutral. What counts as
  neutral comes from the briefing (round 2, D).
- **E9** — With no area picture in the briefing, there is no area call and no guess from terrain;
  the pilot handles it (round 2, B). `(derived)` Verdicts from a briefed position or a one-side
  type still work, because neither needs areas.
- **E10** — A contact believed enemy gets exact-location looks (2026-11-02, *"for enemy units
  especially"*; BL-B12's hook from BL-B110).
- **E11** `(derived)` — A verdict the pilot set stays until the pilot changes it. If Petrovich
  later sees something that contradicts it, he says so and does not flip it.
- **E12** `(derived)` — A contact that may hold units of both sides does not get one side's
  verdict.

### Open assumptions

- **When the area is spoken** — serves the why: within about 2 km of a border, **or** when the
  contact's area differs from the area ownship is in (both are about whether the pilot already
  knows it). Would not: only within 2 km of a border, taken literally (finding 1).
- **Which unit a verdict is on** — serves the why: the perceived contact gets a verdict only when
  its cues agree. A contact near the front that may hold both sides is reported by area, or as
  "mixed", until it resolves. Would not: one verdict per contact from whichever cue fires first
  (finding 2).
- **What a pilot's verdict is** — serves the why: an override that wins, persists while the group
  is lost and found again, and is changed only by the pilot. Would not: one more cue, of the same
  rank as the others (finding 3).
- **Is "hostile" a verdict that changes as range changes** — serves the why: it is said when the
  unit becomes a danger and is not withdrawn aloud every time ownship crosses its range edge.
  Would not: hostile as a fourth verdict value, with every change called out under E6
  (finding 4).
- **"Within reach of us" measured from where** — serves the why: from ownship now, using the
  unit's believed type, never DCS truth. Would not: from the route, or from a DCS type the
  belief does not hold.
- **How close a seen unit must be to a briefed friendly position to be called friendly** —
  serves the why: close, and only if nothing about the unit contradicts it, such as an
  enemy-only type. Would not: "nearest briefed group within a few hundred metres means friendly".
  At a front that is how an enemy gets called friendly, the costly mistake under E4.
- **Facing and movement are what he can perceive** — serves the why: movement from his own
  successive sightings, and facing only at ranges where he could see a hull or turret. Would not:
  heading read from DCS export at any range (finding 5).
- **Where the area lines come from** — the user listed the sources: own airfields, briefed
  groups, target area, briefing text on the front, route legs. Any polygon built from those is
  approximate. E1's correction on the map is what makes that acceptable, so the plan must not ship
  the picture without it.

### Findings

1. **"Only near a border", taken literally, drops round 2's C case** — lens: Purpose
   - Assumption: the area is spoken only when the contact is within 2 km of a border.
   - In the sim: ownship is 1.5 km on the friendly side of a river front. Vehicles appear 4 km
     ahead, 2.5 km past the river, with no type yet.
   - The pilot would hear *"Vehicles, 12 o'clock, 4 km"*, with no area and no verdict. That is
     exactly the call round 2's C example was written to improve.
   - Grounded in: the user's own reason for G, *"If we are in enemy area, then contacts nearby
     are also and 'enemy area' is redundant."* The rule exists to cut what the pilot already
     knows. A contact on the other side from ownship is not that. The main loop's reading already
     left this open.
   - Suggests: speak the area when the contact is near a border, or when its area differs from
     ownship's. Q1.

2. **At the front, one perceived contact can be two sides** — lens: Unit of action
   - Assumption: each contact Petrovich reports gets one verdict.
   - In the sim: clustering is angular (`perception/clustering.py`). Groups a few hundred metres
     apart at 5–6 km merge into one contact, as they should: he cannot tell them apart yet.
     Friendly T-72s pushing across a river toward defending BMPs is one contact, and both sides
     field Soviet types, so type says nothing. A briefed friendly position nearby would call the
     whole contact "friendly".
   - The pilot would hear "friendly" for a contact that includes the enemy. E4 calls that the
     worse mistake.
   - Grounded in: E4 (user's words); the 2026-10-13 group model already listed `mixed` as an IFF
     value (`docs/acceptance/2026-10-13-group-model-and-attention-tiers.md`).
   - Suggests: no single verdict on a contact whose cues disagree or that sits on the line; the
     area until it resolves into groups. Q2.

3. **The pilot's word must not be re-inferred away** — lens: Whose job
   - Assumption: "IFF changes as more is learned" and "the pilot can assign IFF" are combined by
     treating the pilot's verdict as one more cue.
   - In the sim: the pilot sets "the trucks by the bridge are friendly" (he heard it outside
     Petrobrain, or decided it). Two minutes later the trucks move deeper into the friendly area,
     and the movement cue (round 1) says likely enemy.
   - The pilot would hear his own call flipped. He would also hear a verdict change called out
     (E6) that he has to argue with.
   - Grounded in: the pilot owns weapon deployment (`CLAUDE.md`, "Whose job is whose"). An
     identification he sets is his decision about his weapons.
   - Suggests: the pilot's verdict wins and persists. Evidence against it is reported, not
     applied. Q3. Also open: does a pilot verdict follow the group after Petrovich loses it and
     finds it again? (`[[BL-B112]]`/`[[BL-B115]]`, working memory vs kneeboard.)

4. **"Hostile" moves with ownship; every verdict change is called out** — lens: Crew sense
   - Assumption: hostile is the fourth verdict value, so a change to or from it is called out
     under E6.
   - In the sim: a Shilka 2.5 km off the nose. The pilot turns, extends and comes back around it,
     crossing its reach several times in a minute.
   - The pilot would hear "hostile / no longer hostile" on each crossing. A front-seater says
     "Shilka, he can reach us" once, and then warns when it matters again.
   - Grounded in: derived. Hostile depends on where we are; enemy does not. So this is a question
     for the user, not a fact.
   - Suggests: say when it becomes hostile; say nothing as it falls out of reach. Q4. Also: does
     a hostile call jump the reporting queue? *"Dangerous units first"* (2026-11-16, Q5) says yes
     for lists. The bands are `[[BL-B11]]`'s, so the plan must say which of those it takes.

5. **Two of the hostile and verdict cues have no perception channel yet** — lens: Bounded
   knowledge
   - "Ground units firing at us/friendly": `[[BL-B11]]` records that no weapon detector exists.
     `UrgentCall` has only `!inject-urgent` as a trigger.
   - Fighters: MI-7 records that `profile_for` has **no `op_class` row for any aircraft type**.
     Type-based IFF and "fighters are hostile" both need aircraft identified first.
   - Facing: a static unit's heading from export is truth at any range. Only facing he could
     plausibly see counts.
   - Not a concern if the plan names each gap and defers it to an entry. It is one if the plan
     reads these from DCS to fill the gap. E5 ships in part, and the user should hear which part.

6. **Main-loop readings checked against the verbatim words** — no conflict found. "Bias toward
   enemy" (main loop, round 1) matches *"better to be careful, missed enemy is more dangerous."*
   "Terrain alone gives the area, not the verdict" (main loop, round 2) is the user's C example.
   Round 1's *"in known enemy terrain -> likely enemy"* is, after C, spoken as "enemy area", not
   as "enemy".

Vignette (off the happy path), cue order under E4: a T-72 platoon, a type both sides field, sits
400 m from a briefed friendly group's position. It is moving west, deeper into the friendly area.
Cue order says briefed position (friendly) beats movement (likely enemy). E4 says lean enemy when
cues conflict. The two rules disagree, and only the user can rank them. Q5.

### Questions for the user

1. A contact well inside the enemy area while we are still on our side: say "enemy area" even
   though it is far from the line? (Recommend yes.)
2. When both sides may sit inside one contact at the front, should Petrovich give no verdict
   until he can split them, and say the area or "mixed"? (Recommend the area, no verdict.)
3. When you set a verdict, should it stay until you change it, with Petrovich only saying when he
   sees something against it? (Recommend yes.)
4. Hostile: say it when the unit can reach us, and stay quiet as we leave its reach? Should a
   hostile call be made ahead of other reports?
5. A briefed friendly position against an enemy-like cue (movement, or an enemy-only type): which
   wins?
6. Should he say "likely enemy" when it is only from movement, and plain "enemy" from a briefed
   position or a type?
7. Correcting the area picture: by drawing on the brief page map, or by answering briefing
   questions?
8. Should free-text answers (*"what's between us and the target?"*) use IFF in this item, or only
   the contact callouts?

### Answers — user, 2026-12-16, verbatim

> *1 - yes / 2 - yes / 3 - yes / 4 - say nothing on enemy/hostile transitions. / 5 - "suspected
> enemy, friendly position" / 6 - yes, but "suspected" instead of likely / 7 - both. drawing is
> for me, text answers for Petrovich / 8 - callouts only at this stage. Later freetext as well.*
>
> *Nothing detects weapon fire yet -> I think perception already does.*

**Correction to the Findings above (main loop, checked 2026-12-16):** weapon fire *is* perceived —
firing at ownship, a visible unit firing at others, and emitter firing
(`perception/naked_eye_source.py`, aircraft-layer `GET /firing/latest`, `AC-B8`). The "nothing
detects weapon fire" gap is withdrawn. Readings of each answer: `explore-notes.md`, Round 4.
Status after answers: concerns 1–3 settled by Q1–Q3.

## Plan check — 2026-12-16

Performed by the main loop under `/non-agentic-workflow` — **self-review of a plan the same
session wrote**, checked from `plan.md` as written. All three findings were amended into the plan
in the same pass.

**Verdict:** CONCERNS

| expectation | stage | status |
|---|---|---|
| E1 | 2, 3 | met — "Draw on map" areas sheet + Areas card; console answers correct anchors. Which map: question 1 |
| E2 | 6 | met — area rule = ≤ 2 km of border OR area ≠ ownship's (Q1); never "unknown" |
| E3 | 5 | met — briefed position, one-side class, movement; area alone gives no verdict |
| E4 | 5 | met — friendly only from briefed position, one-side class or pilot; Q5 wording leans enemy; U8 keeps movement from saying friendly |
| E5 | 7 | met in part — AD in reach, firing at us, firing visible on an enemy; fighters deferred → [[BL-B163]] (entry cites E5) |
| E6 | 6 | met — change line; enemy↔hostile silent (Q4) |
| E7 | 8 | met — voice override, readback U7 |
| E8 | 3, 6 | met after amendment — neutral area from answers/legend, always spoken (U10) |
| E9 | 5, 6 | met — absent picture → no area token; amended: one-sided anchors count as absent (finding 1) |
| E10 | 9 | met |
| E11 | 8, Co-moving Fields | met — `pilot_set` wins, contradiction spoken once |
| E12 | 5 | met — member disagreement or border straddle → area only |

Open assumptions: all eight settled in the plan (area rule Q1; unit = contact with group unanimity
Q2; pilot verdict Q3; hostile not a change-called verdict Q4; reach from ownship via
`envelope_for`; briefed match = the drawn 1 km circle (U4), with an enemy cue giving "suspected
enemy, friendly position"; movement from belief heading only, no facing; sources as the user
listed, correction shipped in the first batch per U9).

### Findings

1. **One-sided anchors would paint the whole theatre friendly** — lens: Bounded knowledge
   - Assumption: nearest-anchor partition over whatever anchors Stage 1 finds.
   - In the sim: the only attack task is on a mobile target and the briefing text is not read
     (Stage 4 deferred) → friendly anchors only.
   - The pilot would see no border and hear no area token, while the brief page shows everything
     friendly — the picture claims more than the briefing said.
   - Grounded in: E9 (*"Petrobrain needs briefing data about *where* is friendly and *where* is
     enemy area"*).
   - **Amended**: fewer than two sides → no picture; the page asks for an enemy place.

2. **Neutral area could go unsaid** — lens: Purpose
   - Assumption: the neutral area token follows the same border/ownship rule as enemy/friendly.
   - In the sim: ownship over a neutral town; contacts there share ownship's area, so nothing is said.
   - The pilot would not hear "neutral" over exactly the ground where it matters (*"a neutral side
     that must not be engaged"*, round 2 D).
   - **Amended** as U10 (recommend: always say "neutral area"), for the user to confirm.

3. **Fighters deferral had no home** — lens: Purpose. "New backlog entry at DoD" is missing, not
   deferred. **Amended**: `[[BL-B163]]` filed, cites E5.

### Questions for the user

- Is the raster chart viewer ("Draw on map") the map you meant for seeing the area picture, or a
  map on the brief page itself?
- U10 — see plan.

**Answered 2026-12-16** — map: *"chart viewer"*; U10: *"yes"* (verbatim in `plan.md`).

## Plan check — 2026-12-16, Amendment 1

Self-review again (same session). Checked the amended `plan.md` against E1–E12 and the user's
rounds 5–8; only rows whose status changed are listed.

**Verdict:** ALIGNED (open U11–U15 are details, none changes an expectation)

| expectation | stage | status |
|---|---|---|
| E1 | 1, 2 | met — the pilot **gives** the picture (boxes + drawn rows, Send) and sees it on the chart viewer; correction = edit and Send again, on the ground |
| E2 | 6 | met — unchanged rule; area now only from what the pilot gave |
| E3 | 5 | met — known enemy location added as a plain-enemy cue (round 7, 1) |
| E4 | 5 | met — U8 answered "suspected friendly" from movement: user's own call, "suspected" keeps it hedged; a briefed or known position still outranks it |
| E8 | 1, 6 | met — neutral areas box and drawn-colour "neutral" row; always spoken (U10) |
| E9 | 1, 6 | met — nothing given → no picture, silent (round 6, 6) |
| Plan-check finding 1 (one-sided picture) | — | **resolved by design**: nothing is inferred, so a one-sided picture means the pilot gave one side; "only what player specifies" (round 7, 2) |

### Findings

1. **Air-start flights would never get areas** — lens: Unit of action (who can act, when)
   - In the sim: probes and many test cards start in the air; today no full MI run happens for a
     hot or air start, and Send is "on the ground".
   - The pilot would fly an IFF test card from an air start and hear no area at all.
   - Raised as U12 in the plan, with a recommendation. Not resolved here: it is the user's call.

2. **An area-picture revision on the ground must not produce "Update…" lines** — lens: Crew sense
   - Re-sending the boxes while taxiing would flip verdicts of contacts already seen (rare on the
     ground, but possible at a forward base). Amended into Co-moving Fields: no update line for a
     change caused only by a revision before lift-off.

### Questions for the user
- U11–U15 in `plan.md`.

**Answered 2026-12-16** — verbatim in `plan.md`.

## Plan check — 2026-12-16, Amendment 2

Self-review (same session).

**Verdict:** ALIGNED

| expectation | stage | status |
|---|---|---|
| E1 | 1, 2 | met — entry syntax makes what the pilot means explicit; refusals shown per entry |
| E2, E9 | 6 | met — unchanged |

Finding 1 of the Amendment 1 check (air starts never get areas) is **settled by the user**: air
starts are "instant action", out of the intended use; IFF cards are ground starts. Hot ground
starts now get the full run, so a hot-start card works.

Interaction check (two amendments since the goal check): Amendment 1 moved the picture's source to
the pilot; Amendment 2 only fixes its syntax and widens the run to hot starts. Neither changes what
an earlier verdict rule means — the evaluator reads the same `AreaPicture`, whoever filled it.
No finding.

## Plan check — 2026-12-16, Amendment 3

Self-review (same session, `/non-agentic-workflow`; the role file names sonnet, the session runs
Opus). Inputs: `plan.md` "Amendment 3 — perceived IFF", explore rounds 9–11, U16/U17 answered.

**Verdict:** CONCERNS → settled in the plan (both findings follow the user's own words; no question
left for the user)

| expectation | stage | status |
|---|---|---|
| E3 | 10 | met — same cue order, now judged when seen; movement still from successive sightings |
| E4 | 10 | met — unchanged lean; a held verdict only firms up on the next look |
| E5 | 10, 11 | met as **narrowed by the user** (rounds 10–11): hostile = firing at us / seen firing by a believed enemy; air defence in reach dropped; not spoken. At friendlies and tracking us deferred → [[BL-B165]] (filed, cites E5); fighters → [[BL-B163]] (note added: hostile now by firing, type IFF still owed) |
| E6 | 10, 11 | met — change line on a re-look; firing-caused change silent (round 11, 3: firing report only) |
| E10 | 9, 10 | met — looks read combined facts; a held enemy keeps getting looks while unseen |
| E11 | 8, 10 | met — U17 pilot wins over hostile; U16 contradiction line kept |
| E12 | 10 | met — group combine unchanged, now over held beliefs; mates no longer inherit `pilot_set` |
| (round 11, 4) hostile to memory | 12 | **missing before fix** — findings 1–2; met after the plan check fixes |

### Findings
1. **Memory would record the contact's own judgement, not what Petrovich believed** — lens: Unit of
   action
   - Assumption: Stage 12 writes the contact's *held* IFF to its lost entry.
   - In the sim: a column of four trucks; one fires at us. Held: that truck enemy·hostile, the other
     three nothing of their own — they show "enemy, hostile" only through group combination. Lost
     entries are per contact (`_write_lost_entry`), so three of four kneeboard notes say no side.
   - The pilot would read back (later, `[[BL-B115]]`) "trucks" with no side for a column that shot
     at him.
   - Fixed in plan: record the last **combined** belief per contact (Stage 10 keeps it, Stage 12
     reads it).
2. **A unit seen only by its fire never reaches memory** — lens: Purpose
   - `_write_lost_entry` writes non-air-defence contacts only if they cleared the first-entry
     floor; a truck known only from firing at us usually has not.
   - Grounded in: round 11, 4, *"it should go to mission memory and stay as hostile"*.
   - Fixed in plan: hostile → lost entry always, like air defence.

## Whole-plan check — 2026-12-16

Three amendments since the goal check. **Verdict:** ALIGNED (after the two fixes above)

| amendment | earlier decision it touches | meaning changed? | finding |
|---|---|---|---|
| 1 (pilot gives areas) | E1–E3 cue sources | no — same `AreaPicture` | — |
| 2 (syntax, hot starts) | U12 hot-start run | no | — |
| 3 (perceived, held) | Q4 "say nothing on enemy/hostile transitions" | narrower — hostile never said at all; consistent with Q4 | — |
| 3 | E5 / Stage 7 "AD in reach" | **yes, by the user** — removed | recorded in E5 row; BL-B163 note |
| 3 | Stage 5 "every reconcile" + area revision row of Co-moving Fields | yes — an area revision no longer re-judges unseen contacts | intended (plan risk 1); on a ground start contacts in view are re-judged every poll anyway |
| 3 | Stage 8 group-wide `pilot_iff` | no — handler still sets every member | mates' `pilot_set` mark fixed |
| 3 | `[[BL-B112]]` lost-entry floor | **yes** — hostile is a new "always" class | finding 2 |
| 3 | group combination (Stage 5) | **yes** — the believed side of a mate lives only in the combined result | finding 1 |

No protective or flying behaviour is touched ("Sane values" not engaged). No questions for the
user.
