# BL-B12 — Coalition/IFF for contact reports

- [~] **BL-B12 — Coalition/IFF for contact reports — inferred not omniscient.** #status/in-progress

  **Opened 2026-12-16 by the user** (*"open it, start with /explore"*), branch
  `feature/bl-b12-iff`. Explore complete: `plans/bl-b12-iff/explore-notes.md` (three rounds,
  verbatim). Shape it settled: the briefing yields an **area picture** (friendly/enemy/neutral
  areas, from own airfields, briefed groups, target area, briefing text, route — **not** map
  drawings, which most missions lack: *"Needs another mechanism"*), shown and correctable on the
  brief page; Petrovich speaks the **area** only near a border (≤ 2 km, tunable) and an **IFF
  verdict** (friendly/enemy/neutral/hostile) only once the unit itself supports it (briefed
  position, type, movement relative to the front); verdict changes are called out; the pilot can
  set a verdict by voice. "Unknown" is never spoken. The "terrain-control data doesn't exist" line
  below is superseded by that briefing-derived picture. Spans mission-interpreter (`[[MI-B7]]`'s
  awaited consumer) and body-layer.

  Original entry, raised 2026-09-10:
  the new contact-report format (`belief/speech.py`'s `render_contact_report`) has a
  FRIENDLY/ENEMY/HOSTILE/UNKNOWN slot, always `"UNKNOWN"` for now — no coalition/IFF perception
  channel exists (`perception.association`'s own docstring: "no coalition/IFF filtering"), and
  reading `LoGetWorldObjects`'s real ground-truth coalition straight into `Contact` would violate
  the no-omniscience invariant `percept.py` enforces on purpose. **User decision: when built, infer
  coalition from unit-type vocabulary (which types each side is known to field) and world position
  (whose controlled terrain the contact sits in) — not from DCS truth.** Terrain-control data
  doesn't exist in world-model yet either. Not scoped to a specific BL-x milestone. **Do not start
  without the user's instruction.**

  **Hook from `[[BL-B110]]` (2026-11-02):** the user ranks IFF second, after rough location and
  before classification, and wants exact location *"for enemy units especially"*. BL-B110 ranks
  type-identification looks before class looks (the input this inference needs) and limits
  exact-location looks to watched contacts. When this entry is built, "believed enemy" joins that
  exact-location predicate (`plans/expected-area-check/plan.md`, Stage 1, "Priority 4").
