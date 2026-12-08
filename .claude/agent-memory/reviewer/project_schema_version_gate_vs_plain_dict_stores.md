---
name: project-schema-version-gate-vs-plain-dict-stores
description: before flagging a frozen-dataclass-field-with-default as needing a SCHEMA_VERSION bump, check whether the store actually reconstructs dataclasses from stored JSON or only ever reads plain dicts
metadata:
  type: project
---

`fix/briefing-give-up-timer` (c17e61ee..57f7d0f7, 2026-12-08 review) added fields-with-defaults to
two frozen mission-interpreter dataclasses (`Loadout.stations`, `BriefingFacts.ownship_unit_type`)
that are part of `MissionUnderstanding`, which `service/store.py`'s `ReadingStore` persists and
gates on `schema.understanding.SCHEMA_VERSION`. The orchestrator's brief explicitly asked whether
this needed a version bump.

**Finding: no bump needed, and it would not have been an oversight either way** — traced before
concluding:

1. `ReadingStore` **never reconstructs dataclasses from stored JSON.** Its own module docstring
   states this as a deliberate contract ("Loads return plain JSON-shaped dicts, never reconstructed
   dataclasses") — `load_reading`/`load_understanding` return `dict[str, Any]`, not
   `MissionUnderstanding`/`BriefingFacts` instances.
2. Every consumer of those dicts (`service/briefing_text.py`) reads fields with `.get()` and a safe
   fallback (`stations_raw = loadout.get("stations")` → `()`; `facts.get("ownship_unit_type")` →
   `None`), and the fallback value is itself handled gracefully downstream (`_COCKPIT_RADIOS.get((unit_type
   or "", ...))` misses cleanly).
3. So a pre-upgrade stored reading, replayed through the "reused reading" path, degrades (no
   stations printed, generic radio name) rather than `KeyError`ing or printing something
   wrong-looking. `SCHEMA_VERSION` protects assumptions that *are* load-bearing elsewhere in
   `store.py`, not field-level dict access.

**Why: a dataclass default and a `SCHEMA_VERSION` gate look like the same safety mechanism from the
outside, but they aren't — one only matters if something on the load path actually calls
`Dataclass(**stored_dict)`.** Before writing "this needs a version bump" or "this is fine because
it has a default", grep the store module's own docstring/contract first (here it was stated in two
places independently: `store.py` and `briefing_text.py`'s module docstrings both say the same thing
for different reasons).

**How to apply:** whenever a diff adds a field-with-default to a dataclass that is part of any
persisted/cached schema, before flagging a version-bump gap: (a) find where the persisted form is
read back, (b) confirm whether it's reconstructed into the dataclass or kept as a plain dict/JSON,
(c) if plain dict, check every read site uses `.get()`/equivalent with a safe fallback rather than
direct key access. Only if reconstruction happens AND older data would be missing the key is a
version bump (or a migration) actually required.
