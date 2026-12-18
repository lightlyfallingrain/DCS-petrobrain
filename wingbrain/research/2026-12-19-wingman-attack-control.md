# WB-1 — Wingman attack control (target selection and weapon choice)

**Video-game context:** Petrobrain is a hobby add-on for the DCS World flight-simulation **video
game**. Every mechanism below is a scripted interaction with DCS's own simulated AI pilot for a
simulated AI wingman aircraft inside a single-player mission; "target", "engage", "weapon" and
"attack" in this note name simulated game objects and game-engine API calls, not anything that
touches real hardware.

**Date:** 2026-12-19
**DCS version:** not verified locally this session — no DCS install is reachable from this
development environment (this role runs on the Mac/WSL side; DCS runs on the user's Windows
machine, `aircraft-layer/WORKFLOW.md`). The task API shapes documented below (`AttackUnit`,
`AttackGroup`, `EngageUnit`, `EngageTargets`, `Controller.knowTarget`) were all added in DCS
**1.2.4**/**1.2.6** per the Hoggit wiki and have not been reported removed by any source read —
version drift is not expected to remove them, but this is inferred, not confirmed against the
user's current install (the companion flight-control note's version caveat applies identically
here).
**Theatre:** not applicable — no live mission run this session; desk research only.

### Question

Companion investigation to `wingbrain/research/2026-12-18-wingman-flight-control.md` — read that
note first; this one does not re-derive group-vs-unit controller, `setTask`/`pushTask`
route-wipe semantics, or the unresolved player-group-wingman question, all established there and
built on here. Also built on `.claude/agent-memory/investigator/reference_dcs_controller_task_api.md`.

For a Mi-24P AI wingman sitting **in the player's own flight** (player is flight lead), can a
script:
1. make the wingman attack **one specific unit**, chosen by DCS unit id;
2. **choose the weapon** it uses (9K113 Shturm ATGM vs. S-8 rockets vs. the GSh-30 gun pod vs.
   bombs);
3. control *how* it attacks (direction, altitude, number of passes) — the concept document
   expects this to be mostly out of reach;
4. be benchmarked against what the stock F1/F10 "Wingman → Engage" radio menu already does, since
   that menu demonstrably works on a player-group wingman in the shipped game;
5. end/cancel the attack and get the wingman back into formation;
6. report back to wingbrain that the attack happened/finished, via engine events.

### Already known, not re-investigated

- Group vs. unit controller split, `setSpeed`/`setAltitude`, `setTask` wipes the route/queue vs.
  `pushTask` queues, `Follow`/`Escort` rejoin shape, the ED-acknowledged post-"Engage With"
  rejoin bug, and "no runtime group split" — all documented in
  `wingbrain/research/2026-12-18-wingman-flight-control.md` and
  `reference_dcs_controller_task_api.md`. This note cites them rather than repeating them.
- The mission-scripting bridge (`net.dostring_in("scripting", ...)` from Hook state) is how any
  mechanism below would reach the wingman's controller — same channel, no new permission needed.
- `forum.dcs.world` blocks automated fetch (403) for every direct thread URL tried; WebSearch
  snippets were usable (forum-claim-unverified) for most leads cited below.

### Findings

#### 1. Targeting one unit by id

| task | kind | target | detection needed first? | helicopters? | source |
|---|---|---|---|---|---|
| `AttackUnit` | **Main task** (pushed/set directly on a controller, not a route entry) | `unitId` (`Unit.ID`) | **No** — doc: "the targeted unit becomes automatically detected for the controlled group" | listed "For: Airplanes, Helicopters" | Hoggit `DCS_task_attackUnit` |
| `AttackGroup` | Main task | `groupId` (`Group.ID`) | **No** — same auto-detect wording | listed "For: Airplanes, Helicopters" | Hoggit `DCS_task_attackGroup` |
| `EngageUnit` | **En-route task** | `unitId` | **Yes** — doc: "The target must be detected in order for AI to engage it" | "For: Airplanes, Helicopters" | Hoggit `DCS_task_engageUnit` |
| `EngageTargets` | En-route task | `targetTypes` (attribute array, **not** a specific unit) | doc: "Group will only engage detected targets" | "For: Airplanes, Helicopters" | Hoggit `DCS_task_engageTargets` |
| `FireAtPoint` | Main task | a `point` (Vec2), not a unit | n/a | **documented only for "Ground vehicles, ships"** — not aircraft at all | Hoggit `DCS_task_fireAtPoint` |
| `Bombing` | Main task | a `point` (Vec2), not a unit | n/a | "For: Airplanes and Helicopters" — explicitly listed | Hoggit `DCS_task_bombing` |

**Evidence: documented**, for every row's task-type/target-type/detection-requirement
classification — all four cited pages state these facts directly.

**Direct implication for WB-6's "specify a unit by DCS id"**: `AttackUnit` is the right task —
it is the only one that (a) targets one specific unit by id, (b) is a Main task so it can be
pushed/set directly on a controller as an immediate command rather than needing to sit in a
route's en-route task list, and (c) auto-detects the target so no separate `knowTarget`/visibility
step is strictly required by the documented behavior. **`FireAtPoint` is ruled out for this
project's airframe** — it is documented for ground/ship units only, not helicopters, so it is not
a candidate for attacking a map point from the Mi-24P; `Bombing` is the documented point-attack
task for aircraft instead, should a future milestone need "attack this location" rather than
"attack this unit."

**`AttackGroup` as a fallback**: if a future wingbrain only knows a *group* (not which individual
unit inside it), `AttackGroup` is the documented equivalent at group-id granularity — same
auto-detect behavior, same Main-task kind.

**What happens when the target dies — unresolved.** No source read (Hoggit, MOOSE, forum) states
whether an `AttackUnit` task ends cleanly, the AI reports some kind of failure, or the controller's
task queue is simply left empty once the targeted unit is destroyed mid-attack. **Evidence:
absence confirmed across every source checked, not stated anywhere.** This is exactly the kind of
detail only a live run settles — flagged in Unresolved and built into the probe below.

**Immediate-task vs. en-route distinction matters for the mechanism, not just terminology.**
`AttackUnit`/`AttackGroup`/`Bombing` are classified by Hoggit as **Main task** — the same category
`setTask`/`pushTask` are shown operating on directly in every one of that page's own worked
examples (`controller:pushTask(task)`). `EngageUnit`/`EngageTargets` are **En-route task** —
Hoggit's own description of en-route tasks (via the Mission Editor article referenced from every
en-route task page) is that they are normally attached to a *waypoint's* task list and apply
continuously along the route. **Whether an en-route task can equally be `pushTask`'d directly onto
a controller as a one-off immediate command (a pattern this project has seen used informally in
community scripts) is not confirmed by any primary source read this session** — evidence:
inferred from common scripting practice, not documented. For WB-6's narrow need ("attack this one
unit now"), this does not matter: `AttackUnit` already is a Main task, reachable by `pushTask`
without touching this open question at all.

#### 2. Weapon choice

**The `weaponType` parameter is a `Weapon.flag` bitmask**, documented on Hoggit's `DCS_enum_weapon_flag`
page (last edited October 2022 — may be stale for newer weapon categories, not confirmed current).
**Evidence: documented**, for the numeric values quoted; **evidence: forum-claim-unverified**, for
how reliably the AI actually honours a given value (next section).

Flag values most relevant to the Mi-24P's loadout:

- **ATGM (9K113 Shturm)**: `AntiTankMissile = 131072`. This is a specific sub-flag, not one of the
  page's composite "Any" groups. The broader `AnyASM = 4161536` (any air-to-surface missile) and
  `GuidedASM = 1572864` would also admit it, at the cost of also admitting any other guided
  air-to-surface missile the aircraft happens to carry. **No source names a 9M114/9M120-specific
  flag** — ATGM rounds are expected to classify under the generic `AntiTankMissile` bit like any
  other wire/beam-guided anti-tank missile in DCS's weapon database, by the same general-category
  reasoning `AnyASM`/`GuidedASM` rest on, but this has not been read directly from the weapon
  database itself (per the companion `BL-B67` note's own finding 9: the Shturm/Ataka's exact
  internal `Name`/flag membership was not resolved by any source that session either, and remains
  unresolved here too).
- **S-8 rockets (unguided)**: `AnyRocket = 30720` (combines `LightRocket`/`MarkerRocket`/
  `CandleRocket`/`HeavyRocket`).
- **GSh-30 gun pod / cannon**: `GUN_POD = 268435456`, `BuiltInCannon = 536870912`, composite
  `Cannons = 805306368`. MOOSE's own `TaskStrafing` wrapper (read directly from its GitHub source)
  defaults `weaponType` to **`805337088`**, which is exactly `Cannons (805306368) + AnyRocket
  (30720)` — a primary-source-confirmed, already-composed "guns and rockets, not missiles" value,
  reusable verbatim if WB-6 ever wants "strafing run" rather than a pure gun-only or rocket-only
  value.
- **Bombs**: `AnyBomd = 2147485694` — not relevant to the Mi-24P's standard loadout (no bomb
  pylons in this project's prior loadout recon), listed for completeness/fixed-wing cases.
- **"Any weapon" / AI choice**: MOOSE's generic task-builder functions (`TaskAttackUnit`,
  `TaskAttackGroup`, `TaskBombing`) all default an *omitted* `weaponType` to **`1073741822`**
  (`0x3FFFFFFE`, effectively "every flag except the explicit no-weapon and AntiRadarMissile2
  bits") — i.e. MOOSE's own convention for "let the AI pick," confirmed by reading
  `Wrapper/Controllable.lua` directly on GitHub. **Evidence: reproduced from primary source** for
  "this is a real composed value used in a widely-deployed script library," not evidence that DCS
  itself documents `1073741822` as a named "Auto" constant — no Hoggit page names it.

**Does a helicopter AI honour `weaponType` at all? — not confirmed either way for the Mi-24P
specifically.** No source read (Hoggit, MOOSE docstrings) states a helicopter-specific carve-out;
every `weaponType`-bearing task page lists "Airplanes, Helicopters" uniformly. **Evidence:
inferred from the general documentation's uniform wording**, same posture the companion flight
note already took for `setSpeed`/`setAltitude`.

**What happens on a mismatch (flag doesn't match the loadout) — flaky by convergent forum report,
not a single clean documented behavior.** Multiple independent, unrelated forum threads (search
snippets only, not full threads read — **evidence: forum-claim-unverified, but convergent across
several different reporters/eras**) describe different outcomes for the same general situation:
- the AI sometimes refuses to attack at all with a `weaponType` it does not like, and switching to
  a different numeric value is a commonly suggested workaround (no single "correct" value
  reported — trial and error per mission/loadout);
- the AI sometimes **ignores** the stated `weaponType` and expends a different weapon from its
  loadout first regardless (an F-16 with both missiles and guided bombs, `weaponType` set to
  bombs, still fired its missiles first);
- a loadout the AI AI refuses to use with *any* task can sometimes be worked around only by
  changing the loadout itself (reported as an actual ED-acknowledged bug in at least one thread),
  not by changing the script's `weaponType` value.
No source read reports a clean, consistent "refuses cleanly with an error" behavior for a bad
`weaponType` — **the practical expectation to carry into WB-6's design is that `weaponType`
selection is a strong hint, not a guarantee**, and this should be verified for the Mi-24P/Shturm
case specifically by the probe below rather than assumed from these other-airframe reports.

#### 3. How it attacks — parameters honoured, and ROE

- **`direction`, `altitude`, `attackQty`/`attackQtyLimit`, `groupAttack`, `expend`** are documented
  on the `AttackUnit`/`AttackGroup` pages (see table above) with no helicopter-specific carve-out
  stated anywhere — **evidence: documented** for the parameter existing and its stated meaning;
  **evidence: inferred** that a helicopter AI honours each one the same way a fixed-wing AI does,
  since no source distinguishes the two.
- **One forum report (convergent with a known general AI-tasking quirk) says `attackQtyLimit`/
  `attackQty` did not reliably cap the number of attack passes on `AttackUnit`** specifically, and
  that switching the same task to `EngageUnit` fixed it for that reporter — **evidence:
  forum-claim-unverified, single thread** (`forum.dcs.world/topic/342747`, search snippet only).
  Worth testing directly rather than trusting `attackQty=1` to reliably mean "one pass" for a
  Shturm engagement.
- **ROE is a real precondition, not itself part of the attack task.** `AI.Option.Air.id.ROE`
  (set via `Controller:setOption`) takes `WEAPON_FREE`, `OPEN_FIRE_WEAPON_FREE`, `OPEN_FIRE`,
  `RETURN_FIRE`, `WEAPON_HOLD` — **evidence: forum-claim-unverified for the exact value names and
  numeric ids** (a 2015 forum post's call pattern was the clearest source found; the Hoggit ROE
  page itself did not resolve via WebFetch this session — 404/redirect, not confirmed stale vs.
  moved), **but reproduced independently from MOOSE's own `Controllable.lua` source** (`OptionROE*`
  wrapper functions), which is primary-source-adjacent for the fact these five values are real and
  distinct. MOOSE's own doc comments describe:
  - `OPEN_FIRE`: the unit "engages only targets assigned in its tasking" — i.e. **a pushed
    `AttackUnit` task should fire under plain `OPEN_FIRE` ROE**, without needing the more
    permissive `WEAPON_FREE`.
  - `WEAPON_FREE`: engages *any* detected enemy, prioritising tasked targets — broader than
    needed for a single commanded engagement, and risks the wingman engaging something the player
    did not ask it to.
  - `RETURN_FIRE`: only engages a target that has already fired first — **if this is the
    wingman's default ROE** (plausible for a player-group wingman that is meant to stay passive
    until ordered, though no source confirms the *default* value for a DCS player-group AI
    wingman specifically), **a plain `AttackUnit` push might silently not fire** until ROE is
    raised to at least `OPEN_FIRE` first. **Evidence: inferred** — no source states the default
    ROE of a player-group wingman; this is the single largest open question in this section and
    the probe below sets ROE explicitly before attacking specifically to avoid depending on an
    unknown default.
  - `WEAPON_HOLD`: holds fire under all circumstances — the "safe" state a wingman should
    presumably be returned to, or simply left alone, once an attack is cancelled.

**Recommendation implied by the evidence (not a decision made here)**: WB-6's attack mechanism
should set `OPEN_FIRE` (not `WEAPON_FREE`) on the wingman's own controller immediately before
pushing `AttackUnit`, rather than relying on whatever ROE the mission/group started with — this is
the narrowest ROE that is documented to make a tasked attack fire, and it does not also license
the wingman to engage anything else it happens to detect.

#### 4. The stock F1/F10 "Wingman → Engage" menu as a benchmark

**The stock menu's internal implementation is not readable from any Lua-accessible source** — it
is compiled into the simulation engine's own flight-AI code, not exposed as mission-editor Lua
(no `missionCommands`/trigger-action source was found for it; this is different from an
author-placed F10 radio command, which *is* ordinary mission Lua). **Evidence: absence confirmed
across the search done this session, not read from any decompiled or documented source** — no
claim is made here about what the menu does internally, only about what can be observed from
outside it.

**What the menu's own submenu structure implies, though, is informative** — a DCS-attachment menu
listing (search result, not independently verified by opening the attachment) shows the stock
"Engage" submenu offering category options: **Ground Targets, Armour, Air Defenses, Utility
Vehicles, Infantry, Ships, Bandits** — i.e. target-*category* selection, not "attack this specific
unit I am looking at." **This shape matches `EngageTargets`' attribute-array targeting far more
than `AttackUnit`'s single-unit-id targeting** — **evidence: inferred from the menu's own category
labels**, not confirmed by reading the underlying call. If this inference holds, the stock menu is
evidence that *category-based* engagement works reliably on a player-group wingman (it ships in
the base game and is widely used), but it is **not** evidence that a specific-unit `AttackUnit`
push works the same way — the two are different tasks with different detection requirements, per
the table in section 1, and the stock menu's reliability does not transfer.

**No source found describes a script triggering the stock menu's own commands directly** (e.g. a
`Command`/`SwitchAction` equivalent for the built-in wingman menu, as opposed to an
author-registered `missionCommands` item). Not pursued further — `AttackUnit` on the wingman's own
`Unit` controller is the more direct and more precisely-targeted mechanism for WB-6's stated need
("specify which target AI engages... by setting a certain unit by DCS id"), and does not depend on
reverse-engineering an opaque built-in menu.

**Convergent, specific forum evidence that an "Engage With [a chosen weapon]" **command** —
whether through the stock menu or triggered similarly — causes a **post-attack rejoin
failure**, while the **plain, unqualified** "Engage" (no weapon specified) does not**: a
December-2025 forum thread (search snippet, not the full thread) describes an A-10C II wingman
that stops responding to any rejoin-formation order after an "Engage With [weapon]" command
specifically, with a May-2026 follow-up in the same thread confirming the wingman is "almost
always orbiting after the attack and won't rejoin," and the same poster explicitly notes "the
generic 'Engage' command does not trigger it." **Evidence: forum-claim-unverified, but the
weapon-choice/no-rejoin correlation is stated directly by the reporter, not just an adjacent
bug.** This is directly relevant to WB-6: **choosing a weapon for an attack and getting a
rejoin failure afterward may not be two independent risks — they may be the same risk**, on this
engine version at least for the A-10C II (different airframe; not confirmed for the Mi-24P). The
probe below specifically compares a weapon-chosen `AttackUnit` run against a plain
no-`weaponType` run to see whether this correlation reproduces.

#### 5. Ending the attack and rejoining

- `Controller.popTask()` — "removes the top task from the tasking queue" (Hoggit `DCS_func_popTask`,
  **evidence: documented** for the one-line description; the page gives no detail on what the AI
  does immediately afterward — resumes the next queued task, falls back to its route, or goes
  idle — **evidence: absence confirmed, not documented**).
- `Controller.resetTask()` is linked from the same page but undocumented on it — **no primary
  source found describes it at all this session**; `reference_dcs_controller_task_api.md` already
  established `setTask` clears the whole queue including the route, which is the nearest
  documented analogue, but `resetTask` specifically remains unconfirmed.
- `Controller.hasTask()` returns a boolean, "true if the controller currently has a task" (Hoggit
  `DCS_func_hasTask`) — **evidence: documented** for the call itself; **inferred, not stated**,
  that a transition from `true` to `false` reliably signals "the attack finished" rather than, say,
  "the AI gave up" or "the AI is between tasks for an unrelated reason." Worth polling in the probe
  as a cheap signal, cross-checked against the kill/no-kill event trail from section 6.
- **Rejoin mechanism**: `Follow` pushed on the wingman's own `Unit` controller, per the companion
  flight-control note — not re-derived here. **The specific risk flagged in section 4 (weapon-chosen
  engagement correlating with rejoin failure) is additive to the already-documented general
  post-"Engage With" ED bug** `wingbrain/research/2026-12-18-wingman-flight-control.md` already
  cites (`forum.dcs.world/topic/383624`) — same underlying class of problem, now with a specific
  claim about *which* variant of the engage command triggers it.

#### 6. Reporting back to wingbrain

- **No DCS event named "task complete" exists** in any source read — the standard event list
  (`S_EVENT_SHOT`, `S_EVENT_SHOOTING_START`/`_END`, `S_EVENT_HIT`, `S_EVENT_DEAD`/`S_EVENT_CRASH`)
  is already fully catalogued in this project's own prior research
  (`.claude/agent-memory/investigator/reference_firing_events_channel.md`,
  `project_damage_and_firing_events.md`) — **evidence: documented**, confirmed already-shipping
  for ground-unit gunfire via the production Hook script. **Not yet confirmed for an AI *aircraft*
  firing an ATGM** (that prior work covered ground AAA/gun units specifically) — the production
  Hook's `ALLOWED_KINDS` (`SHOOTING_START`/`_END`, `SHOT`, `DEAD`, `CRASH` — **not** `HIT`) would
  need the wingman added as a watched initiator, or a dedicated probe-side `world.addEventHandler`
  the way the flight-control probe's own dostring bridge already proves out for other state.
- **`S_EVENT_SHOT` is the natural "attack started" signal** (fires once per weapon release,
  already confirmed live for the player's own rockets per `BL-B67` finding 8 — the missile/rocket
  appearing as a new `LoGetWorldObjects` entry at the same poll). **`S_EVENT_DEAD`/`S_EVENT_CRASH`
  on the *target* unit is the natural "attack succeeded" signal.** Neither has been observed live
  for a wingman-fired ATGM specifically — this is new ground for the probe, not a re-confirmation
  of already-shipped behavior.
- **Recommendation implied, not decided here**: wingbrain's own attack-report mechanism should
  subscribe to `S_EVENT_SHOT` (initiator = the commanded wingman) for "attack has started," and to
  `S_EVENT_DEAD`/`S_EVENT_CRASH` (initiator = the targeted unit) for "attack succeeded," falling
  back to `hasTask()` polling only as a lower-confidence "attack ended, outcome unknown" signal —
  mirroring the production firing-events Hook's own event-driven posture rather than adding a new
  polling mechanism.

### Mechanism comparison table

| mechanism | targets by unit id? | weapon choice honoured? | detection needed first? | ends how | helicopter-specific notes |
|---|---|---|---|---|---|
| `AttackUnit` (Main task, pushed on wingman's `Unit` controller) | **yes** (`unitId`) | documented param, **flaky per convergent forum reports on other airframes** — not confirmed clean or confirmed broken for Mi-24P/Shturm | **no** — auto-detects target per doc | unresolved what happens at target death; `popTask`/`resetTask` cancel, documented behavior after cancel unresolved | no helicopter carve-out found anywhere; untested for Mi-24P specifically |
| `AttackGroup` | group id only, not a single unit | same as AttackUnit | no — auto-detects | same as AttackUnit | same |
| `EngageUnit` (En-route task) | yes (`unitId`) | documented param; one forum report says `attackQty` capping is more reliable here than on `AttackUnit` | **yes**, explicitly documented | unresolved; `priority` param suggests it competes with other en-route tasks rather than running alone | untested for Mi-24P; en-route-task-as-immediate-push is itself unconfirmed |
| `EngageTargets` (En-route task) | **no** — attribute/category only | documented param | yes, explicitly documented | n/a — runs continuously, not a one-shot attack | matches the stock menu's own category shape (inferred) |
| `FireAtPoint` | no — a point, not a unit | documented param | n/a | n/a | **documented ground/ship only — not a helicopter candidate at all** |
| `Bombing` | no — a point, not a unit | documented param | n/a | n/a | documented for helicopters explicitly; candidate for a future "attack this location" need |
| stock F1/F10 "Engage" menu | no — category-based by its own submenu labels (inferred) | category submenu, not a specific flag (inferred) | unknown (opaque engine code) | unknown | reliability on a player-group wingman is the base game's own default behavior, so presumed solid — not independently tested this session |

### Reproducible Test

No live DCS access this session. A probe Hook script, following this project's own established
convention (`petrobrain-wingman-flight-control-probe-hook.lua`'s structure: staged
`net.dostring_in` bridge calls, `pcall`-wrapped, logged to `dcs.log` with a distinct prefix, a
persistent `_G` table carrying census state across calls) is drafted and syntax-checked at:

`wingbrain/research/probes/petrobrain-wingman-attack-control-probe-hook.lua`

It runs these stages against a live hostile ground unit found at mission start: census (player,
wingman, nearest hostile ground unit by distance), `knowTarget` (the user's explicitly-granted
no-omniscience exception, handing the AI the target id directly), set ROE to `OPEN_FIRE` on the
wingman's own controller, push `AttackUnit` with the ATGM flag (`AntiTankMissile`), sample
position/ammo and drain a live `S_EVENT_SHOT`/`S_EVENT_HIT`/`S_EVENT_DEAD` event queue throughout,
cancel via `popTask`, push `Follow` to rejoin, then run a **second** `AttackUnit` on a different
unit with the rocket flag (`AnyRocket`) to compare weapon-choice behavior and rejoin outcome
against the first run, and finally a **third** run with a deliberately mismatching flag
(`AnyBomb`, which the Mi-24P does not carry) to observe the mismatch behavior directly instead of
relying on other-airframe forum reports.

**`DCS.setUserCallbacks` and the flight-control probe — chainable, not confirmed conflicting.**
Hoggit's own description of `DCS.setUserCallbacks` says it "adds the functions defined in the
table" (not "sets"/"replaces"), and the DCS Hooks folder is documented to load every file in it —
**evidence: documented wording only, no source read explicitly confirms two separate Hook files
each calling `setUserCallbacks` coexist without clobbering each other.** Treated as
**probably additive** (each file's own call is independent, same posture this project's existing
multi-Hook-script setup already takes for granted — e.g. the production LOS and firing-events
Hook scripts both call it and are deployed together) but **not proven this session** — the two
probes (flight-control and attack-control) are written so each uses its own distinctly-named
callback table and its own distinctly-prefixed log line, so if they do conflict in practice the
`dcs.log` output itself will show exactly how (one hook's lines simply stop appearing, or an error
surfaces at load). **Recommended: fly them in the same sortie, as the task asked, but watch for
either probe's log prefix going silent partway through as the tell for a real conflict**, rather
than assuming either outcome.

**Steps for the user to fly this (a test card can be made from this):**

1. Mission setup: a single-player Mi-24P mission with **at least one AI wingman** in the player's
   own flight, loaded with **both ATGMs (9M114 Shturm) and S-8 rockets** (so the probe's weapon-flag
   comparison has something real to select between). Place **two or more hostile ground units**
   several kilometres ahead, in open terrain, **with no active air-defence capable of shooting the
   wingman down** (the probe is testing attack-task mechanics, not survivability). A mission with
   no enemy air defences at all is the simplest safe setup.
2. Copy `petrobrain-wingman-attack-control-probe-hook.lua` to `Saved Games\DCS\Scripts\Hooks\`,
   alongside (not replacing) `petrobrain-wingman-flight-control-probe-hook.lua` if both are being
   flown in one sortie, per the user's own request.
3. Take off, form up, and fly toward the hostile units for the probe's run time (see the file's own
   header for the exact stage timings). Do not issue any wingman-related radio commands yourself
   during the run, so the log reflects only the probe's own actions.
4. **While it runs, watch and note**: does the wingman turn toward the first target and actually
   fire a Shturm around the ATGM stage; does it hit/does the target die; does it return to
   formation after the `Follow` push; does the second run (rockets) and third run (mismatched
   flag) behave differently from the first, and from each other.
5. After the run, read `Saved Games\DCS\Logs\dcs.log`, filter for `WingbrainAtkProbe`, and bring
   the full filtered log back along with the observation notes from step 4.
6. Delete the probe Hook script afterward (both probes, if flown together).

### Possible Approaches

- **If `AttackUnit` with an explicit `weaponType` and `OPEN_FIRE` ROE works cleanly on the
  player-group wingman for the Shturm**: this is the direct mechanism for WB-6 — `knowTarget` (or
  rely on the task's own auto-detect, per section 1) to identify the target, `setOption(ROE,
  OPEN_FIRE)`, `pushTask(AttackUnit)`. Recommended primary mechanism if confirmed.
- **If `weaponType` turns out as flaky for the Mi-24P as the other-airframe forum reports suggest**:
  fall back to an un-flagged `AttackUnit` (letting the AI pick from its loadout) for the "engage
  this unit" half of WB-6, and treat "choose the weapon" as a best-effort hint rather than a
  guarantee — matching the concept document's own stated expectation that *how* the AI attacks is
  "likely... outside what we can do from lua." This degrades WB-6 gracefully rather than blocking
  it: a wingman that attacks the right unit with whatever weapon it picks is still most of the
  value the player asked for.
- **If the weapon-choice/rejoin-failure correlation from section 4 reproduces for the Mi-24P**:
  WB-6/WB-3 should not assume a rejoin command always succeeds after an attack with an explicit
  weapon flag specifically (narrower risk than "any attack," per the forum evidence) — a fallback
  (re-issue `Follow`, or accept that the wingman stays in its post-attack orbit until the mission
  ends) is worth a line in WB-6's own plan, on top of the general rejoin-bug line the flight-control
  note already recommended for WB-3.
- **If `AttackUnit`'s detection claim ("automatically detected") makes `knowTarget` unnecessary in
  practice**: the no-omniscience exception WB-6 grants can stay narrower than originally scoped —
  `knowTarget` would only be needed if a future milestone wants the AI aware of a target *before*
  issuing the attack task itself (e.g. for a "spot and prepare" behaviour), not for the attack
  task's own targeting to work.
- **For "how it attacks"**: given the concept document's own low expectation here, do not invest
  further investigation time in `direction`/`altitude`/`attackQty` fidelity beyond what the probe
  observes directly — this matches the project's effort/value posture for a capability the user
  already expects to be mostly out of reach.

### Unresolved

- **Everything the probe is built to test** is unresolved pending a live flight: whether
  `AttackUnit` actually fires a Shturm at a player-group wingman's commanded target; whether
  `weaponType` is honoured, ignored, or causes a refusal for this airframe/weapon pair
  specifically; whether the weapon-choice/rejoin-failure correlation reported for the A-10C II
  reproduces for the Mi-24P; what happens to the task/queue when the target dies mid-attack;
  whether `knowTarget` changes anything observable given `AttackUnit`'s documented auto-detect.
- **The default ROE of a player-group AI wingman** — not found in any source. The probe sets
  `OPEN_FIRE` explicitly specifically to avoid depending on this, but it remains an open fact
  about the engine worth knowing for its own sake (e.g. whether a wingman would ever
  self-initiate fire on a detected threat without any command at all, under whatever its mission
  default is).
- **Whether `DCS.setUserCallbacks` is genuinely additive across separate Hook files** — treated as
  probably true from the wording and from this project's own existing multi-Hook deployment, but
  not confirmed by any source that discusses multiple registrations explicitly. The combined
  sortie (both probes) is itself the test, if the user chooses to fly them together.
- **Whether an en-route task (`EngageUnit`/`EngageTargets`) can be `pushTask`'d directly as an
  immediate command, bypassing a route waypoint entirely** — not confirmed either way; not needed
  for WB-6's `AttackUnit`-based recommendation, but would matter if a later milestone wants
  `EngageUnit`'s detection-gated behavior instead.
- **The exact internal weapon-database `Name`/flag membership of the 9M114 Shturm / 9M120 Ataka**
  — carried over unresolved from `aircraft-layer/research/2026-10-29-bl-b67-loadout-and-atgm-object-recon.md`
  finding 9; relevant here because it bears on whether `AntiTankMissile` is in fact the flag DCS's
  own weapon database assigns to this specific round, versus some other classification not
  anticipated by this note's reasoning from the general flag taxonomy.
- **Full text of the forum threads cited above was not read** — `forum.dcs.world` returns 403 to
  automated fetch. Worth the user opening by hand if more confidence is wanted before WB-6 is
  planned:
  - `forum.dcs.world/topic/342747-attack-group-expend-parameter-work-around` — `attackQty`
    reliability report (AttackUnit vs EngageUnit).
  - `forum.dcs.world/topic/245807-ai-planes-not-using-specified-weapons` — `weaponType` ignored,
    missiles fired before bombs despite setting.
  - The December-2025/May-2026 A-10C II "Engage With" rejoin-failure thread (title not captured
    verbatim from the search snippet; found via the query cited in the Findings section — worth
    the user re-searching forum.dcs.world directly for "Engage With command results in wingman not
    responding to re-join formation command" if the exact thread is wanted).
  - The Hoggit `AI.Option.Air.id.ROE` page itself returned a non-documenting result (redirect or
    moved page) via WebFetch this session — worth the user opening
    `wiki.hoggitworld.com` directly and searching "ROE" if the authoritative numeric id/value table
    is wanted rather than the MOOSE-source-derived account above.
- **DCS version actually installed on the user's Windows machine** — not checked this session,
  same gap the companion flight-control note already flagged; `dcs.log`'s own header or
  `autoupdate.cfg` would settle it in the same sortie as either probe.
