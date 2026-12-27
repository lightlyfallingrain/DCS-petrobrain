# BL-B12 — Coalition/IFF for contact reports

- [x] **BL-B12 — Coalition/IFF for contact reports — inferred not omniscient.** #status/done live check not recorded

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

  **First batch done 2026-12-16** (`feature/bl-b12-iff`, merged `84456a1c`; Stages 1, 2, 4, 5, 6
  of `plans/bl-b12-iff/plan.md`, Amendments 1–2). Explore rounds 5–8 changed the shape: **the
  pilot defines** the front and the areas (U1, nothing inferred) on the brief page's "Questions for
  Player" card in an explicit syntax (`line(…)`, `polygon(…)`, `area(…)`, a bare snail square; U11),
  Send on the ground only; drawn colours/lines become rows; MI's console is retired (closes
  `[[MI-B7]]`); hot ground starts run MI (U12). Petrovich speaks "Enemy/Suspected friendly …"
  verdicts from belief + briefing (known enemy location, briefed friendly circle, one-side class,
  armour moving deeper near the front), ", enemy area" near a border or across from ownship
  (neutral always), and "Update, <what> <where> is <IFF>." on a change. Self-reviewed (non-agentic
  mode); performance measured and mitigated (17 ms/poll at 150 contacts); security APPROVED.

  live check not recorded: card https://claude.ai/artifact/BPJVV4mGDNG4PRhjGYuHcL (source
  `docs/acceptance/2026-12-16-bl-b12-iff-card.md`), fly from `main`, ground start.

  **Second batch done 2026-12-16** (`feature/bl-b12-iff`, merged `8d6e9c4b`; Stages 3, 7, 8, 9 and
  Amendment 3's 10, 11, 12). Explore rounds 9–11 changed "hostile" before it flew: **every IFF
  verdict is perceived** — judged only on a new look at the unit and held until the next one
  (*"Petrovich needs to *look at* a unit to IFF it"*); **hostile = seen firing** (at us, or a
  believed enemy seen firing), never spoken (*"firing report only"*), sticks, and is written to
  mission memory as hostile (`Entry.iff` filled, schema 3); the "air defence in reach" cue built in
  Stage 7 was removed. Also: the brief page's free-text box is read by the model at Send, every
  grid reference checked against the pilot's own words (Stage 3); voice `set identification
  <what> <where> is friendly|enemy|neutral` with readback, the pilot's side sticks and a contrary
  cue is told once as "Check identification, … looks …" (Stage 8, U16/U17); believed enemies
  join exact-location looks (Stage 9). Self-reviewed (non-agentic mode); performance measured —
  a poll with nothing newly seen costs 3 ms at 150 contacts after a group-verdict fix; security
  APPROVED (one low finding accepted). Card republished at the same URL covering both batches —
  one sortie clears both; fly from `main`, ground start.

  Split out, open: `[[BL-B163]]` (fighters as hostile), `[[BL-B164]]` (truth-log scoring),
  `[[BL-B165]]` (firing at friendlies, tracking us). Known deviation unchanged: an areas re-send on
  the ground can still trigger "Update…" lines (rare, not built).

  Next-milestone check (second batch): nothing downstream invalidated. A believed side and a
  perceived hostile flag now exist in belief and mission memory; attack-run and danger logic can
  read them (second-order, unused). Mission memory has no reader yet — the first one must
  validate `Entry.iff` per field (`notes/mission-memory-bl-8.md`).

  Next-milestone check: the second batch builds on this unchanged; nothing downstream invalidated.
  Attack-run and danger logic can now read a believed side (second-order, not yet used).
