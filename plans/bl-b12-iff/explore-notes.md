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

## State at the end of the conversation

Explore complete (no speculative questions left). Next: goal-aligner with these notes, then
Architect. Spans two subprojects: mission-interpreter (area picture from the briefing, brief-page
map, correction questions, neutral side) and body-layer (IFF belief per contact/group, verdict
changes called out, area callout near borders, hostile, player voice override).
