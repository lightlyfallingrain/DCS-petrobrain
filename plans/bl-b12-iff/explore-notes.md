# BL-B12 — Coalition/IFF: explore notes

Opened 2026-12-16 (user: *"open it, start with /explore"*). Entry: `body-layer/ROADMAP/BL-B12.md`.

## Already known before this conversation

- **Infer, never read DCS truth** (2026-09-10): side from unit-type vocabulary + whose terrain.
- **Type prior** (MI-7, 2026-12-07/08): per-side `op_class` set from every group incl. hidden;
  *"for IFF purposes yes, but belief must not know there is one."* No position, count, exact set.
- **Fog of war** (2026-12-07): own-side positions known and briefed; enemy positions only as own
  units would have reported them (MI-7 Stage 8, deferred).
- **Priority** (2026-11-02): 1 detection + rough location, 2 IFF, 3 classification, 4 exact
  location (*"for enemy units especially"*).
- **Pre-IFF rule** (2026-11-16): a seen unit is never called friendly unless a source says so.
- **MI-7 already transports** `type_prior`, `territory` (mission drawings + legend answer) and
  `friendly_flights` on `RuntimeMissionUnderstanding`; no body-layer consumer. `[[MI-B7]]` waits
  on this consumer for the legend question.
- BL-B12's "terrain-control data doesn't exist" line is stale on the drawings half; but see below.

## Round 1 — 2026-12-16, verbatim

On MI-7's territory source:

> *"the filled areas the mission author drew on the map" -> most missions fo not have filled
> areas on map. Needs another mechanism.*

Q1, how a crew tells friend from foe:

> *All of those, depending on the mission and coalitions*
> *- If soviet vs NATO, then by type. If both sides use same types, that does not work.*
> *- known friendly position -> friendly. Known enemy position -> enemy.*
> *- in known enemy terrain -> likely enemy. Known friendly terrain -> likely friendly.*
> *- near frontline: which way units are facing/moving. Units usually face the other side. And
>   units attacking into the other side advance into the other side, so they move away from their
>   own territory and deeper into the opposing coalition territory. -> If armored units are moving
>   away from frontline, they are probably advancing into not-their-own territory. Using this
>   rule, armored units moving deeper into opposing coalition territory are likely friendly.
>   Armored units moving deeper into friendly territory are likely enemy units.*
> *- one important factor would be what ground commanders tell on radio, but that is not
>   implemented, it's a (far) future roadmap idea.*

Q2, which mistake is worse / say "unknown"?

> *never say "unknown" as that is the default. Give best guess, that is valuable as well. It's
> better to be carefull, missed enemy is more dangerous.*

Q3, hostile vs enemy:

> *with hostile I meant something that is an active danger, not just enemy unit. Air defense
> within range, fighters, ground units firing at us/friendly.*

Q4, can the verdict change:

> *yes. Must change if/when more is learned and that changes the IFF. This must be then called
> out.*
> *- also, Player can assign IFF to unit/group.*
> *- wording to be defined, but something like "set identification, <what> <where> is
> friendly/enemy/neutral"*

### Reading (main loop, not yet confirmed)

- **Cues, strongest first:** known position (briefed) → type, where sides differ → terrain
  (likely) → near the front, facing/movement direction (likely). Radio from ground commanders:
  far future, not this item.
- **Territory needs a source other than map drawings**, since most missions have none.
- **"Unknown" is never spoken**; it is the silent default. A best guess is spoken. Bias toward
  enemy when unsure: a missed enemy costs more than a wrong "enemy".
- **Hostile = enemy + active danger** (AD in range, fighters, firing at us or friendlies) — the
  bridge to `[[BL-B11]]`.
- **IFF is a belief that changes**, and a change is called out. **Player override** by voice,
  per unit/group: *"set identification, <what> <where> is friendly/enemy/neutral"*.

## Round 2 — 2026-12-16, verbatim

A, territory sources (shown: own airfields on F10, briefed friendly groups, target area and
briefed enemy positions, briefing text on the front, route legs): *"yes, like that"*.

B, no cue at all (same types, no terrain picture, nothing briefed):

> *That's a possible but very unrealistic mission scenario. We will leave that for Player to
> handle. Petrobrain needs briefing data about *where* is friendly and *where* is enemy area.*

C, early contact with no type yet:

> *"Vehicles, 2 o'clock, 6 km, enemy area" -> that gives the fact it's enemy area, but leaves out
> IFF verdict -> data for player to decide. When/if Petrovich can tell more and IFF, then update.*

D, neutral/civilian:

> *this is relevant in missions where there is a neutral side that must not be engaged. Such
> missions are rare. In such case, call neutral out. Briefing needs to provide info about what is
> neutral if any.*

### Reading (main loop, not yet confirmed)

- **Two separate things are spoken:** the *area* a contact is in ("enemy area") is a fact from
  the briefing picture; the *IFF verdict* ("enemy"/"friendly"/"neutral") is a judgement about the
  unit, spoken only once something about the unit supports it (briefed position, type, movement).
  Terrain alone gives the area, not the verdict.
- **The area picture is a briefing product** — where friendly, enemy and (if any) neutral areas
  are. Without it, IFF is the player's job; no fallback guessing.
- **Neutral is called out** when the mission has a neutral side; the briefing must say what is
  neutral.

## Round 3 — 2026-12-16, verbatim

Shown: a sample transcript (area-only first call, verdict on movement, briefed friendly, verdict
update, player override, hostile Shilka). Then:

E, should the pilot see the area picture before take-off:

> *yes, see it on the map and be able to correct it. This is also where the briefing questions
> come in.*

F, does "hostile" ship with IFF or wait for `[[BL-B11]]`:

> *ship with IFF*

G, is "enemy area" on every first call too much:

> *good point. If we are in enemy area, then contacts nearby are also and "enemy area" is
> redundant. -> Say "enemy/friendly area" when they are near to the borderline (say <= 2km,
> configurable).*

### Reading (main loop, not yet confirmed)

- **The area picture is shown on the brief page map and correctable by the pilot**; the MI
  briefing questions are the correction channel — this is the consumer `[[MI-B7]]` waits for.
- **Hostile ships in this item**, as a verdict: enemy + active danger (AD in range, fighters,
  firing at us/friendlies). Needs per-type engagement range, which is knowledge, not perception
  (`[[BL-B11]]`'s 2026-09-20 correction).
- **The area is spoken only near a border**: contact within 2 km (tunable) of an area boundary.
  Open for the plan: also when the contact's area differs from ownship's but is far from the line?

## Round 4 — goal-check questions (`alignment.md` Q1–Q8), 2026-12-16, verbatim

> *1 - yes*
> *2 - yes*
> *3 - yes*
>
> *4 - say nothing on enemy/hostile transitions.*
> *5 - "suspected enemy, friendly position"*
> *6 - yes, but "suspected" instead of likely*
> *7 - both. drawing is for me, text answers for Petrovich*
> *8 - callouts only at this stage. Later freetext as well.*
>
> *Nothing detects weapon fire yet -> I think perception already does.*

### Reading (main loop, not yet confirmed)

- **Q1:** the area is also spoken when the contact's area differs from ownship's, however far
  from the line.
- **Q2:** a contact that may hold both sides gets the area only, no verdict, until split.
- **Q3:** a pilot-set verdict sticks until the pilot changes it; Petrovich only says when he sees
  something against it.
- **Q4:** enemy↔hostile transitions are not spoken (neither entering nor leaving reach).
- **Q5:** briefed friendly position vs an enemy-like cue → *"suspected enemy, friendly position"*
  (both facts spoken; the verdict leans enemy, per "missed enemy is more dangerous").
- **Q6:** weak-cue verdicts (movement alone) say **"suspected enemy"**; briefed position or a
  one-side type gives plain "enemy".
- **Q7:** the brief-page map drawing is for the pilot; the text answers to briefing questions are
  Petrovich's correction channel.
- **Q8:** contact callouts only in this item; free-text answers later.
- **Weapon fire is already perceived** (checked 2026-12-16): `perception/naked_eye_source.py`
  carries `targets_ownship` (firing at us), a visible unit firing at others
  (`plans/taking-fire-visible-shooter/debug.md`) and `PROVENANCE_EMITTER_FIRING`, fed by
  aircraft-layer's `GET /firing/latest` (`AC-B8`, `plans/emitter-visibility/plan.md`). The goal
  check's "nothing detects weapon fire" is wrong; the firing-at-us/at-others hostile rows have an
  input. Open for the plan: whether "firing at others" knows the target is a friendly.

## Round 5 — plan answers U1–U10, 2026-12-16, verbatim (also in `plan.md`)

> *U1 - frontline - it's a line, it has start point, possible midway points and end point. Those
> points can be given by user in any of the supported coordinates. This is players job, to define
> frontline and/or friendly/enemy areas. - friendly/enemy areas are polygons or grid squares (that
> become polygons internally)*
> *U2 - player responsibility · U3 - when ground start, WP0 and WP1 and last landing waypoint.*
> *U6 - "update, <what> <where> is <IFF>" · U8 - yes, that is one case where it's important to
> check and not fire on friendlies · map - chart viewer.*
> *continue exploring with me, methods of determining friendly/enemy areas*

Explore continues on how areas are defined (round 6, below, once answered).

## Round 6 — how areas are defined, 2026-12-16, verbatim

Shown: a mock "Areas" card (frontline points, friendly side, enemy squares/polygon). Then:

> *1 - yes, U3 points tell the friendly side*
> *2 - past the ends, no activity is expected. Eg. impassable terrain.*
> *3 - any grid, use the briefing pages setting.*
> *  - snail is particularly usefull here, I could say CU 5 is friendly. Or CU 6-1-3 has enemy
>   units. Or CU 1-1-3, CU 3-5-2-1, CU 4-3-3 id frontline. Of CU 7-5 is enemy and CU7-7 friendly.
>   Increasing presicion, or larger area.*
> *4 - area beats line*
> *5 - console answer, but console quesions and answers need to be moved to the briefing page: at
>   top of page, quesions and text boxes. Send button.*
> *6 - then behave as if there is no front, no areas. Say nothing. In peace time missions, this is
>   normal.*
> *7 - later*

### Reading (main loop, not yet confirmed)

- **Friendly side of the line** = the side holding WP0, WP1 and the landing waypoint (ground start).
- **The line has no area past its ends** — nothing expected there; no extension.
- **Coordinates in the brief page's own grid setting** (MGRS or snail). Snail fits naturally: a
  square at any depth is an area (`CU 5` large, `CU 6-1-3` small); a list of squares is a line.
- **Area beats line** where both apply.
- **Input moves to the brief page**: questions + text boxes at the top, a Send button — replacing
  the console for these answers.
- **Nothing given → no front, no areas, silent** (peace-time missions are normal).
- **In-flight changes: later.**

## Round 7 — 2026-12-16, verbatim

Shown: a mock of the brief page's top box (frontline / friendly / enemy areas / enemy units at /
neutral, Send).

> *1 - separate "known enemy locations" and "enemy area". First is know to contain units, latter
>   is suspected to contain units.*
> *2 - no, only what player specifies*
> *3 - fixed + extra box that model will read and analyze if user enters text*
> *4 - what are the questions that console asks? Explore this with me before starting.*
> *5 - on ground*

### Reading (main loop, not yet confirmed)

- **Two enemy kinds:** *known enemy locations* (known to contain units → a contact there is plain
  "enemy", the twin of a briefed friendly circle) and *enemy areas* (suspected → area token only).
- **No inference between areas**: a gap the player did not cover has no area.
- **Input:** fixed boxes per kind, **plus** one free-text box the model reads and turns into the
  same kinds when the player writes in it.
- **Console questions:** to be explored (round 8) before any build.
- **Send accepted on the ground only.**

## Round 8 — the console questions, 2026-12-16, verbatim

Shown: the console's three question kinds (ownship; mission summary 2a/2b; map legend per filled
colour) and what each answer does today (nothing downstream, MI-B7).

> *1 - drop it*
> *2 - drop these*
> *3 - yes to all these*
> *4 - yes, launcher.sh already starts MI, all interaction is to be via briefing page*
> *5 - drop it. There's the briefing ready line (has to trigger at quesions phase) that already
>   directs user to look at the briefing.*

### Reading (main loop, not yet confirmed)

- **Ownship and summary questions are dropped.**
- **Map legend** becomes a page row per drawn colour — *"Red shaded area near Kafr Nubl: [enemy
  area ▾]"* (enemy area / known enemy location / friendly / neutral / ignore) — filling the area
  boxes; a **drawn line** is offered as "frontline?".
- **The console goes away**; all interaction is via the brief page (`launcher.sh` starts MI).
- **Petrovich's "questions waiting" line is dropped**; the existing "briefing ready" line must fire
  when the page reaches its questions phase, not only when the run is done.

Explore on area definition considered complete; open details go to the plan as `U<n>`.

## Round 9 — hostile must be perceived, 2026-12-16, verbatim

Context: segment 3 found Stage 7's in-reach check (`iff._cue_in_reach`) is a second, simpler copy of
the store's watched-contact engagement check, run for every enemy contact every poll. Offered:
A keep, B one rule from the store's engagement state for every enemy. The user:

> *"since hostile is someone firing (at us) and there is already detection in preception for when
> someone is firing (at us), why not have it a push event from perception to IFF?"*

> *"B, but with the following*
> *- not for every contact, use perception's logic.*
> *- `hostile` is also something that needs to be perceived*
> *- therefore, perception must be the source*
> *- do `hostile` check *only* for units Petrovich is currently looking at with eyes or optics*
> *- if perception detects someone firing, check `hostility`"*

### Reading (main loop, not yet confirmed)

- Hostile is a **perceived** property, like classification — set by perception, not computed by
  IFF from geometry every poll. Stage 7's `_cue_in_reach` over all enemies goes.
- Checked **only** for a unit under Petrovich's eyes or optics right now.
- A detected firing **triggers** a hostility check (not merely sets the flag).
- Open: what he must see to judge hostile; whether firing makes him look; how long it sticks;
  this branch or a new entry.

## Round 10 — the whole IFF is perceived, 2026-12-16, verbatim

> *"The whole IFF feature has to work like that as well. Petrovich needs to *look at* a unit to IFF
> it.*
>
> *1 - it tracking us. But that we cannot tell atm. defer. For only, only unit firing at us.*
> *2 - firing at us or at friendlies immediately marks it hostile. Treat it like an enemy alert
> level. `enemy` is "passive" enemy unit. `hostile` is enemy actively shooting at us or other
> friendly units. If unit IFF is already enemy, no need to say 'hostile' aloud, instead report a
> unit firing.*
> *3 - until drops out of his attention*
> *4 - this branch"*

### Reading (main loop, not yet confirmed)

- **Every IFF verdict is perceived**: judged when Petrovich looks at the unit (eyes or optics), then
  held as belief — not recomputed for every contact every poll. Applies to Stages 1–9, not only
  hostile.
- **Hostile = firing at us or at friendlies, nothing else for now.** "Tracking us" (radar/turret)
  deferred — not observable today. Stage 7's in-reach check goes.
- **Hostile is an alert level above enemy**, set immediately by a detected firing. A unit already
  believed enemy that starts firing: no "hostile" word, the existing firing report is said instead.
- **Hostile lasts until the unit drops out of his attention.**
- **Built on `feature/bl-b12-iff`**, before DoD.
- Recon (main loop): the collector resolves a firing unit's target only as *"ownship or not"*
  (`perception/emitters.py`, `Emitter.targets_ownship`); "at friendlies" is not observable as such.

## Round 11 — proposals answered, 2026-12-16, verbatim

Proposals shown: (1) a look = any eye/optic sighting, verdict judged then and held; (2) firing at
us → hostile always; firing not at us → hostile only if already believed enemy (silent), else no
change; (3) no-verdict unit firing at us says *"Hostile, truck 2 o'clock"*; (4) "drops out of
attention" = contact lost.

> *"1 - yes*
> *2 - yes*
> *3 - firing report only. the hostile report is more usefull for 'contact is firing at friendlies'
> but that is not yet possible*
> *4 - On secong though, it should go to mission memory and stay as hostile."*

### Reading (main loop)

- **"Hostile" is never spoken for now.** Any firing gives the existing firing report only; the
  word waits for "firing at friendlies" becoming observable.
- **Hostile is kept, not expired**: when the contact is lost it goes to mission memory still
  hostile (and, by the same path, with its verdict).

## State at the end of the conversation (rounds 1–4; superseded on area sources by round 5)

Explore complete (no speculative questions left). Next: goal-aligner with these notes, then
Architect. Spans two subprojects: mission-interpreter (area picture from the briefing, brief-page
map, correction questions, neutral side) and body-layer (IFF belief per contact/group, verdict
changes called out, area callout near borders, hostile, player voice override).
