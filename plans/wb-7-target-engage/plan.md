# WB-7 — Player commands, stage 2: set target and engage

Roadmap: `wingbrain/ROADMAP/WB-7.md`. Context: Petrobrain is a single-player DCS World video-game add-on.
Workflow: non-agentic (self-review only, user direction 2026-12-25). Branch `feature/wb-7-target-engage`
from `experiment/codex` at `0e0dad69`. Builds on WB-4 radio rules (`config/rules/wingman.lua`), WB-5
shared belief and WB-6's `attack` goal (`plans/wb-6-attack/plan.md`, reported only in git history once removed).

## Goal

On the radio the player sets the wingmen's target with Petrovich's own target wording, and orders the
attack with "engage". The wingman attacks the units of that contact one by one, reports, and rejoins.

## Decisions Requiring User Input

- **U1 where frame.** **Answered (2026-12-25):** the player's aircraft: same words, same meaning as
  telling Petrovich.
- **U2 group target.** **Answered:** work through the group: after one unit burns, the next live
  member of the same contact, until none is left or a new order comes.
- **U3 speech.** **Answered:** full set: readback on set target, "Engaging." on engage, "Target
  destroyed." when the group is done, "Unable, no target." / "Unable, target lost." / "Say again
  target." (ambiguous). Lines in `wingman.lua`.
- **U4 extras.** **Answered:** `engage <filters>` (set and engage at once), `engage with <weapon>`,
  `disengage`/`abort`. Not `set target boresight`.
- **U5 design.** **Answered (2026-12-25):** approved.

## Design

```mermaid
flowchart LR
  R["radio: set target armor 2 o'clock"] --> L["wingman.lua: wingman.set_target(slots)"]
  L --> CC["CrewConsole._choose_attack_target / _resolve_referent_target<br/>(Petrovich's resolver, ownship frame)"]
  CC -- contact id --> M["WingbrainManager.submit {kind: set_target, contact}"]
  E["radio: engage [with rockets]"] --> L2["wingman.engage(weapon)"] --> M
  M --> W["Wingbrain: target contact; on engage: attack nearest live member"]
  J["body.py closure: contact → object ids<br/>(perception sources' object-id map)"] --> W
  W -- "attack goal, unit name (WB-6)" --> DCS[(wingman)]
  W -- "group done" --> T["trigger wingman-target-destroyed → 'Target destroyed.'"]
```

| Layer | Owns |
|---|---|
| `wingman.lua` | Patterns and lines. `set target <filters:target_filters>`, `target <filters:target_filters>`; `engage`, `engage target`, `engage <filters:engage_filters>`; `disengage`, `stop attack`, `abort` → `wingman.rejoin()`. Category `wingman`; sharing wording with intercom rules is allowed (WB-4). |
| `rules/actions.py` | `wingman.set_target(descriptor, clock, sector, relative, band, referent, range_km, mark, mark_sector, unheard, wingman)` and `wingman.engage(weapon, wingman)`. State queries before queueing; refusals still address the wingmen so one answers. |
| `CrewConsole` | Unchanged resolver, called through one new thin public method returning `(contact_id \| Choice \| None, lines)`; no task, watch or speech side effects. |
| `WingbrainManager` | Commands `set_target`, `engage`; view adds `target` (contact id); passes the join closure to each wingbrain. |
| `Wingbrain` | `target_contact` (wingbrain state). Engage → `attack` goal on the nearest (to the wingman) live member. On a member burning/dead/gone: the next live member, else trigger `wingman-target-destroyed` and `rejoin`. |
| `perception` sources | New read-only `object_ids_for(observation_ids)` over the existing `_object_id_to_last_observation_id` map (naked eye and hybrid). |
| `body.py` | Closure `contact_object_ids(contact_id) -> frozenset[int]`: the contact's `contributing_observation_ids` → both sources' `object_ids_for`. |

**Action results:**

| Action | ok | refusals (`reason`) → line |
|---|---|---|
| `set_target` | `text`: `render_target_readback` of the contact ("Target, armour, 2 o'clock.") | `SAY_AGAIN` (unheard part or `Choice`) → "Say again target."; `NO_CONTACT` → resolver's own no-contact line; `NO_WINGMAN` → nobody answers |
| `engage` | – (rule says "Engaging.") | `NO_TARGET` → "Unable, no target."; `TARGET_LOST` (contact gone from belief, or no member object known) → "Unable, target lost." |

- **Weapon words** (Petrovich's `engage` slot): `missiles` → `atgm`, `guns` → `cannon`, `rockets` →
  `rockets`; a named weapon is used alone for every member (WB-6 U5).
- **Members** are re-read at every pick, so units Petrovich sees later join; only objects his
  perception put in this contact count (knowledge bound). Liveness and position come from the feeds
  the wingbrain already reads (unit-velocity life, `is_burning`, world-objects position).
- **Target lifetime:** set target replaces it; disengage keeps it (engage again resumes); it is
  cleared when the group is done. A new flight goal ends an attack (WB-6) and keeps the target.
- **Addressing:** no number yet (WB-9): every wingman gets the same target and picks its own nearest
  member, so two wingmen may share a unit.

**Where this departs from existing patterns:**

- A second sanctioned truth/belief join, like `belief_truth_log`: belief contact → DCS object ids,
  only into the wingbrain and only to name the unit to DCS (WB-6's narrow exception). Nothing goes
  back into belief.
- The resolver reads Petrovich's store, which is each wingbrain's belief today (WB-5). WB-10 must pass
  the wingbrain's own store to it; not generalised now.
- A wingman never asks Petrovich's "which one?": ambiguity is "Say again target." (U3).

## Stages

1. **perception + body wiring**: `object_ids_for` on both sources; the closure; tests.
2. **wingbrain**: commands `set_target`/`engage`, target state, member pick, work-through, trigger
   `wingman-target-destroyed`, view. Tests on synthetic feeds.
3. **rules**: actions, `wingman.lua` rules and lines, README "Wingman actions", `check_rules.py`
   dry run.
4. Self-review (`review.md`), full suites, ask before integrating.

## Verification

- Synthetic: set target by descriptor/clock/sector/range/mark/referent resolves the same contact
  Petrovich's resolver does; Choice → say again; engage without target → unable; contact gone →
  target lost; engage picks nearest live member; work-through after burning/dead/gone; group done →
  trigger + rejoin; named weapon kept across members; disengage → rejoin, target kept; radio-only
  (intercom never runs these); readback by the first wingman.
- `subproject-checks.sh body-layer --verify`, full body-layer suite, audio-adapter checks (patterns).
- Live: none agreed.

## Risks

- A contact whose objects later split into other contacts loses them; the attack ends early
  ("Target destroyed." possibly said with units left alive). Acceptable stage-2 limit.
- The `Choice` case means "nearest vs most dangerous"; a player saying only "set target" with a
  vague where may hear "Say again target." more often than Petrovich asks.
- Several wingmen on one contact may duplicate a unit (no addressing until WB-9).
