# Briefing-reading fields — real-bytes check against two sample missions

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
here concerns the simulated mission file format; nothing here controls real hardware.

Checked directly against `win-mac-sync/from-windows/t/mi-24-syria-flaming-aleppo/M04.miz` (read via
the vendored Lua parser, not committed — third-party content) while planning
`plans/mi-briefing-reading/plan.md`. Equivalent to an investigator pass; done directly because the
evidence (parsing the real file) is more certain than a web/forum search, and this subproject's own
convention (`miz/reader.py`'s own docstring) is to write such parsers against a real sample.

- **`unit.payload`** — `{pylons, fuel, flare, ammo_type, chaff, gun, restricted}`. `fuel` is in kg;
  `pylons.<N>.CLSID` names the mounted weapon (a GUID or a named string like
  `"{2x9M114_with_adapter}"` — resolving a CLSID to a human name needs a lookup table this
  subproject doesn't have yet, see the plan's loadout stage).
- **`unit.Radio`** — `{"1": {channels: {...}, modulations: {}, channelsNames: {}}, "2": {...}}`, one
  entry per radio set on the aircraft, each a channel-number → frequency-MHz map. This is the
  player's own aircraft's preset table — "your aircraft's own radio presets" in the explore notes.
- **`unit.callsign`** — `{"1": N, "2": N, "3": N, "name": "Springfield11"}`. The numeric triple is
  DCS's callsign-family/flight/element encoding; `name` is the human-readable string actually shown
  in the DCS UI.
- **`group.task`** — a plain string (`"CAS"` in the sample), the Mission Editor's own group-level
  "Task" dropdown. Distinct from the route point's own nested `ComboTask`/`EngageTargets` structure,
  which is not needed for the brief.
- **`group.frequency`/`.modulation`/`.communication`/`.radioSet`** — the group's own single
  "primary" comms frequency (MHz) + AM/FM modulation flag + two booleans. This is a different thing
  from `unit.Radio`'s per-radio preset table; both exist independently.
- **`route.points[0].airdromeId`** — an integer referencing DCS's own airfield database, not
  resolvable from the mission file alone. The departure airfield's *name* ("AB/FARP: Taftanaz")
  therefore cannot come from this field directly — see the plan's risk note on using WP0's already-
  enriched `world_ref` place name instead, which is a position lookup already in the pipeline (MI-2),
  not a new seam.
- **`mission.drawings.layers`** — five layers keyed `1`–`5`, named `Red`/`Blue`/`Neutral`/`Common`/
  `Author` in the sample (confirmed: `Common` carried all 34 objects in this mission; the per-
  coalition layers were empty here but are a real, distinct structure, not a naming convention this
  subproject invented). Each object carries `visible: bool`, `primitiveType` (`"Polygon"`/
  `"TextBox"`/...), `colorString`/`fillColorString` (ARGB hex), and either `points` (polygon
  vertices, planar offsets from `mapX`/`mapY`) or a circle/text shape. `visible: false` is how the
  sample's one hidden "Free Syrian Army" label is marked — confirms the explore notes' finding that
  a drawing object can itself be author-only, same posture as a hidden unit group.

None of this contradicts anything in `2026-09-12-miz-file-structure.md`/
`2026-09-12-miz-validation-against-real-sample.md`; it extends them with fields neither note's
real-bytes check happened to exercise (payload, radios, callsigns, group task, drawing layers).
