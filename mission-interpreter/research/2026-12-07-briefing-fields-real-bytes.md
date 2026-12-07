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

## Added 2026-12-07, second pass — own-side friendly-flight data and the bullseye (U3, bullseye amend)

Checked against both sample missions this time (`M04.miz` / Flaming Aleppo, and
`Mi-8MTV2 - Syria - Rescue Angels.miz`), because the first pass's `unit.callsign` note above turns
out to describe only one of two real shapes.

- **`unit.callsign` has two real shapes, confirmed across the two missions, not one.** Rescue
  Angels: a bare integer (`["callsign"] = 800`, `241`, `242`, `124`, `225`, `226` — exactly the
  numbers the explore notes' own worked example names). Flaming Aleppo: the `{1, 2, 3, name}`
  mapping already recorded above (`"Enfield11"`, `"Springfield11"`, `"Springfield12"`). Both are
  real, current-DCS-version output, not an old-vs-new format difference this project can assume
  away — a NATO-callsign-preset group gets the mapping shape, a plain-number-callsign group gets
  the bare integer. Any reader of this field must handle `int | Mapping[str, Any] | None`; the
  mapping's `name` key is the human-readable string ("Springfield11") to use when present, the bare
  integer is the human-readable value itself when it isn't.
- **`group.frequency`/`.modulation`/`.communication`/`.radioSet`** — confirmed again on Rescue
  Angels' CAP/EAW/strike groups (241, 242, 124, 225/226): each own-side group below ownship carries
  its own single `frequency` (MHz, e.g. `122.8`) and `modulation` (0/1 = AM/FM) — distinct from
  `unit.Radio`'s per-radio preset table (which only the player's own unit needs for the brief's
  radio-presets line; a wingman/CAP/EAW group's `unit.Radio` is not read for this feature).
- **Each friendly flight above is its own single-aircraft group, not one group with several
  units.** Rescue Angels' "2 x Mi-24 CAP, callsigns 241, 242" is two separate `Group` entries (one
  unit each), not a two-unit group — confirmed by each group's `units` table having exactly one
  entry. `count` for a friendly-flight record is therefore `len(group.units)`, generally 1, but the
  field is still needed since nothing guarantees every mission keeps this convention.
- **`mission.coalition.<side>.bullseye`** — `{x, y}` in DCS's native planar coordinates, present on
  every side's `Coalition` node (confirmed on all three sides of both missions). Flaming Aleppo's
  three sides are all `{x: 0, y: 0}` (this mission never set a real bullseye — the mission author's
  choice, not a parse failure); Rescue Angels' `red` side (the player's own) is a real non-zero
  point (`x: 136187.16`, `y: 64335.01`), matching the explore notes' "bullseye: Reynhali." This
  confirms the bullseye amendment: it is a code-read fact (`Coalition.bullseye`, own side only),
  named via the same world-model place lookup `departure_field_name` already uses (not the model,
  not the prose) — `{x: 0, y: 0}` resolves to whatever place-name lookup gives the origin (almost
  certainly nothing nearby, so `None`/omitted), which is a correct outcome for a mission that never
  set one, not a bug to paper over with a guessed name.

## Added 2026-12-07, third pass — drawing-object geometry per primitive type (U5, territory carries the shapes)

Checked directly against Flaming Aleppo's `mission` file (unzipped alongside `M04.miz`, parsed with
the vendored Lua parser) via `mission.drawings.layers[4]` (`Common`, the layer that carries every
object in this sample — the per-coalition layers are empty here). 34 objects total: 12 `Polygon`
(9 `free`, 1 `rect`, 3 `oval` — the Flaming Aleppo note above said "11 filled polygons... 3 ovals,
2 lines"; the real count is 12 `Polygon` + 2 `Line`, with one of the 12 being the invisible-fill
`rect` the note's visual count naturally missed), 2 `Line`, 20 `TextBox`.

- **`Polygon` / `polygonMode: "free"`** (9 objects) — `points` is a dict keyed `1..N`, each
  `{x, y}`, **relative to the object's own `mapX`/`mapY`** — every sampled object's first point is
  `{x: 0, y: 0}`, confirming the offset is from the drawing's own anchor, not an absolute
  coordinate. No `angle`/`width`/`height` fields present on this shape. Absolute DCS map coordinate
  per point = `(mapX + point.x, mapY + point.y)`.
- **`Polygon` / `polygonMode: "rect"`** (1 object, "Polygon-1") — no `points` field at all;
  instead `mapX`, `mapY` (centre), `width: 98049.78`, `height: 69746.75`, `angle: 0`. This object's
  `fillColorString` is `"0xff000000"` — see the alpha finding below; it is excluded from
  `Territory` despite being the only `rect`, because its fill is fully transparent.
- **`Polygon` / `polygonMode: "oval"`** (3 objects) — no `points`; `mapX`, `mapY` (centre), `r1`,
  `r2` (two radii, e.g. `470.35`/`501.92` — a near-circle, not a true circle), `angle`. All three
  have `fillColorString: "0x00000000"` (alpha `0x00` — fully transparent) and `colorString:
  "0x000000ff"` (opaque black outline) — outline-only circles, consistent with a decorative or
  range-ring overlay, not a territory marker. None would be carried even if ovals were supported.
- **`Line`** (2 objects) — `points` in the same relative-offset shape as `free` polygons, plus
  `closed: False` on both, and no `fillColorString` field at all (only `colorString`). One line's
  points span roughly 18 km in `x` — consistent with the explore notes' "front line (XXX)" on the
  territory kneeboard image.
- **Colour format is `RRGGBBAA` (alpha last byte), not `AARRGGBB`.** Confirmed from the real fills:
  `"0xff000000"` (the `rect`, alpha `0x00`, fully transparent — correctly excluded),
  `"0x00800028"`/`"0xffff0028"`/`"0xff000028"` (green/yellow/red territory fills, alpha `0x28`,
  translucent — correctly included), `"0x0080001e"` (green, alpha `0x1e`, more translucent still —
  included). This is the basis for the "filled area" selection rule: `visible: True` **and**
  fill alpha byte non-zero.
