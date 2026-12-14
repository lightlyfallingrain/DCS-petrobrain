### Goal

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

Let the pilot pin a numbered, shared crew reference point on the map — his own current position,
a point offset from an earlier mark by heading/bearing and distance, or a point named by a spoken
snail grid reference — so later commands ("scan near mark 5", "fly to mark 6") can act on it. Three
new command forms, plus a fix to the two legacy forms ("mark here", "mark target") that already
exist, all converging on one readback ("mark N") and one failure split ("say again" vs.
"unable, &lt;why&gt;").

**Architectural note for the user**: this plan touches coordinate-system design (grid-north offset
math on the UTM grid, MGRS-zone disambiguation for a spoken snail reference with no zone/band
spoken) — exactly the class of work `architect.md`'s own header flags for an opus re-run. I
completed it at my own (sonnet) effort since the task was dispatched to me directly, verified the
one load-bearing numeric claim by actual computation (see Decision D6) rather than by reasoning
about it, and kept the zone-disambiguation design deliberately narrow (single-zone assumption,
flagged as a limitation) rather than building full multi-zone resolution. If you want a deeper
pass on the UTM/snail-zone design specifically, re-run this with an opus override before
Implementer starts.

### Prior work / inputs checked

- `body-layer/ROADMAP/BL-19.md`, `plans/set-mark/explore-notes.md`, `plans/set-mark/alignment.md`
  (read in full, including the 2026-12-11 "Answers" section that supersedes the roadmap's own
  "sits on the ground" line — **marks are DCS `(x, z)` only, no altitude at all**, for every mark
  kind, see Decision D1).
- `plans/speech-rules/plan-multi-pattern.md` (merged, `[[BL-17]]`) — `when.speech(id, patterns,
  category, handler)` now accepts a Lua array of phrasings; this is the mechanism the explore
  notes asked for and it is already on `main`.
- `body-layer/config/rules/README.md`, `audio-adapter/src/rule_patterns.py` (slot-type grammar,
  word-set fuzzy matching, `_WORD_REPAIR_FLOOR`), `body-layer/src/rules/actions.py` (the
  `ActionContext`/`Action`/`ActionParam` shape, `EFFECTOR_ACTIONS`'s `request_effector_write`
  closure pattern), `body-layer/src/rules/engine.py` (`say`/`unable`/`digits`, the `ok=false ->
  RuleUnable -> unable(reason)` dispatch).
- `body-layer/src/mission_memory/{marks,entries,store}.py` — the current `mark_here`/`mark_target`
  write path, `EntryPosition` (already has `y: float | None`, no schema change needed), the
  mark-index minting invariant in `store.append`.
- `body-layer/src/body.py` `_mark_here_fn`/`_mark_target_fn`, `crew_console.py`'s
  `_handle_mark_here`/`_handle_mark_target`/`mark_here_fn`/`mark_target_fn` fields,
  `audio-adapter/src/vocabulary.py`'s legacy `mark_here`/`mark_target` phrase table.
- `dcs-coords/src/dcs_coords/{snail,mgrs,projections}.py` — confirmed pure, in-process, no second
  converter needed.
- `.claude/scripts/gq.sh`/`memory-search.py`: no prior plan or memory covers mark geometry,
  snail-zone disambiguation, or PTT-release ownship capture; `plan-multi-pattern.md`'s own "Second-
  order effect" section already names this plan as its intended consumer.

### Investigator: not invoked

Nothing here depends on an unverified DCS-internals fact (file format, scripting-API behaviour).
The one genuinely load-bearing claim — "a two-letter MGRS 100 km square does not repeat inside one
DCS theatre" — is pure coordinate geometry over already-registered, already-sourced projection
parameters (`dcs_coords.projections.THEATRE_PROJECTIONS`) and already-published theatre bounding
boxes (`world-model/research/2026-10-04-multi-theatre-afghanistan-caucasus-recon.md`,
`2026-09-05-m7-syria-theatre-extent.md`, `2026-10-05-kola-caucasus-theatre-recon.md`). I verified
it by computation rather than reconnaissance — see Decision D6.

### Existing constants checked

No existing `tuning.*`/`body-layer/config/defaults.toml` entry governs mark position, offset
geometry, or PTT-release timing (grepped `body-layer/src/` and `defaults.toml` for `MARK`,
`SNAIL`, `PTT_RELEASE`, `OWNSHIP_HISTORY`). This plan adds two new behaviour-affecting constants
(Stage 3's ring-buffer depth, Stage 1's max distance), declared through `tuning.py` per root
`CLAUDE.md`'s standing rule — see Stage 1/3 below.

### Design Overview

```mermaid
flowchart TD
    A["Pilot speaks a mark command"] --> B["audio-adapter: STT + rule match\n(rule_patterns.py, new slot types)"]
    B -->|"no pattern matches\n(garbled number, bad letter, '0' digit)"| SA["Petrovich: 'say again'"]
    B -->|matched: token + slots + PTT-release t_wall| C["GET /transcripts/poll\n(TranscriptEvent)"]
    C --> D["body-layer poll loop:\nCrewConsole.handle_command\ndispatches the Lua rule"]
    D --> E{"which mark rule?"}
    E -->|"mark_here\n(4 patterns)"| F1["mark.here()"]
    E -->|mark_target| F2["mark.target()"]
    E -->|set_mark_from| F3["mark.from_mark(origin, bearing, distance)\nor mark.from_waypoint(...)"]
    E -->|set_mark_snail| F4["mark.snail(letter1, letter2, digits)"]
    F1 --> G1["ActionContext.mark_ops.here()\nlooks up ownship @ PTT-release\n(ring buffer, Stage 3)"]
    F2 --> G2["ActionContext.mark_ops.target()\nresolves selected attack-run target"]
    F3 --> G3["ActionContext.mark_ops.from_mark()\nmark N's x,z -> UTM -> offset -> x,z\n(grid north, Stage 4)"]
    F4 --> G4["ActionContext.mark_ops.snail()\ntry every theatre zone/band\n+ letters/digits -> x,z\nkeep in-bounds, nearest wins\n(Stage 4, D7 revised)"]
    G1 & G2 & G3 & G4 --> H["mission_memory.marks\n_mark_position(x, z, y=None, ...)\nMissionMemory.append(kind='mark')"]
    H -->|ok| I["say: 'mark N'"]
    H -->|origin mark/waypoint unknown| J1["unable, no mark N /\nunable, no waypoints yet"]
    H -->|computed point outside built region| J2["unable, not on this map"]
```

### Decisions

- **D1 REVISED (2026-12-13) — a mark gets DCS's own ground height, after it is set.** User,
  verbatim: *"Modify Set Mark functionality - when Mark is set, get's the terrain elevation at that
  location from DCS. - save terrain elevation to Mark data."* and *"query from DCS along the flight
  law poll. add to Mark data when DCS query returns"*. Why it changed: pointing the optics at a
  mark needs the right look angle, and the angle error is height error / range (30 m off at 1 km
  is 1.7°, a miss for the 9K113). The world-model store could not supply it: every built
  `*-full.sqlite` elevation grid is SRTM at 500 m, not DCS's own terrain. Mechanism: the mark is
  written `(x, z)`, `y=None`, read back at once as before; its point rides after the flight law's
  terrain grid on `POST /command/terrain_points` (`land.getHeight` in the line-of-sight Hook), and
  when DCS answers, `marks.add_mark_elevation` appends a replacement mark (same index, `y` = ground
  height, metres above sea level) that strikes the original. Gives up after 30 s. The mark is still
  a ground point, never an altitude the pilot gave. A grid of heights around a mark (steep ground)
  was discussed and deferred: *"simple solution first. Just the mark elevation, no grid."*
- **Mark ≠ contact (2026-12-13).** User: *"Separate mark and contact. They are not the same
  thing."* `mark_target` copies the contact's position at that moment and writes
  `belief_ref=None`; the contact's mission-memory chain never names a mark, and a later sighting
  never strikes one.

> Superseded in part by **D1 REVISED** above: a mark now gains `y` = DCS ground height after it is
> set. Kept as written — the "a mark means the same thing however it was made" reasoning still holds.

- **D1 — every mark kind is `(x, z)` only, `y=None`, always.** The 2026-12-11 answer ("Marks are
  x,z, not z[y]. No altitude") is written as a blanket statement about what a mark *is*, not
  scoped to "mark current position" alone. It is applied uniformly to `mark_here`, `mark_target`,
  and the two new forms — not only the three forms the "So:" paragraph names — because a mark
  consumed later by "scan near mark N"/"fly to mark N" must mean the same thing regardless of how
  it was made (alignment E8). `EntryPosition.y` stays `float | None` (used by `group`/
  `air_defence` entries) — only the mark call sites change what they pass for it.
- **D2 — all five mark forms (2 legacy + "mark current position" as a 4th pattern of the same
  legacy rule, + from-mark/bearing/distance, + snail) share one readback: `"mark N"`.** No
  "set", no `"on <contact>"`, no echoed number/square/landmark (alignment E4/E7).
- **D3 — `mark_here`/`mark_target` are ported from the Python token dispatcher onto Lua rules +
  actions**, not kept as a second track alongside the three new Lua-rule forms. Reason: the explore
  notes' own worked example for *why* multi-pattern rules were built is "mark here"/"mark this
  position"/"remember this location"/"mark current position" as four phrasings of **one** rule —
  building that rule in Lua while leaving `mark_target` on the old Python closure path would split
  one command family across two mechanisms for no reason. `CrewConsole.mark_here_fn`/
  `mark_target_fn` fields, `_handle_mark_here`/`_handle_mark_target`, and the two F10-era closures
  in `body.py` are removed outright, matching how `turn_heading_relative` already left the Python
  dispatcher in `[[BL-17]]` Stage 2.
- **D4 — origin-mark bearing offsets use grid north of the origin mark's own natural UTM zone**,
  not a theatre-wide or universal grid. This is what "lined up on a grid line" on the chart viewer
  actually means for a point near a zone boundary, and it is what the user accepted by moving on
  (explore notes G1) plus the later answer ("grid heading... for now, regardless").
- **D5 — `"heading"` and `"bearing"` are two spellings of the same anchor word**, not two slot
  types. The existing `heading` slot type (exactly 3 digits, anchor-less per `[[BL-B129]]` D6) is
  reused unchanged; the pattern text itself carries `<anchor:heading|bearing>` as an ordinary
  word-set literal ahead of the slot. No new slot type for this.
- **D6 — the "two-letter square doesn't repeat per theatre" claim is confirmed true for Syria,
  Afghanistan and Caucasus, and false for Kola.** Computed directly (pure `_utm_zone` arithmetic,
  no `pyproj` needed for this check — see the worked numbers below) from each theatre's own
  published WGS84 bounding box:

  | theatre | real UTM zones spanned | MGRS column-letter groups `(zone-1)%3` | safe? |
  |---|---|---|---|
  | Syria | 36, 37 | 0, 2 | yes — no repeat |
  | Afghanistan | 41, 42, 43 | 0, 1, 2 | yes — 3 consecutive zones, each group used once |
  | Caucasus | 37, 38 | 0, 1 | yes — no repeat |
  | Kola | 32–38 (7 zones) | 1, 2, 0, 1, 2, 0, 1 | **no** — zones 32/38 share both the column group *and* the row-letter parity (both even), a genuine collision candidate inside the theatre's own extent |

  This is why Stage 4's snail resolution deliberately does **not** try to be theatre-wide for every
  theatre — see D7.
- **D7 (REVISED, user design review 2026-12-11) — a spoken snail reference is resolved by trying
  every `(zone, band)` the loaded theatre covers, not just ownship's own.** Original design (below,
  struck) resolved the zone/band from ownship's current position alone. Superseded because the
  Caucasus 37/38 boundary runs at 42°E, between Kobuleti and Kutaisi — a pilot sitting at Kobuleti
  (zone 37) naming a square that is actually in zone 38 near Kutaisi would have resolved to the
  wrong point or been wrongly refused, and this is an ordinary single-theatre case, not an edge
  case confined to Afghanistan/Kola. New rule: for each `(zone, band)` pair the loaded theatre's
  `THEATRE_PROJECTIONS` entry covers, build the full snail reference string with that zone/band and
  resolve it to `(x, z)`; keep only the candidates whose resulting point lands inside the loaded
  theatre's own built-region bounds (same `load_only_region`-derived bounds check as before); if
  none are in bounds, `"unable, not on this map"`; if exactly one is, use it; if more than one is
  (D6's own finding says this is only reachable on Kola), use the one nearest ownship's current
  position. This replaces the ownship-only lookup everywhere it was going to be used — Stage 4's
  `resolve_snail`, its tests, R3, and the Design Overview diagram are updated below to match.

  ~~Original (struck, superseded by the above): a spoken snail reference's zone/band is resolved
  from *ownship's current position*, not enumerated across the theatre. The player names no zone
  or band ("Charlie Uniform 5 dash 1 dash 6"); the simplest correct reading is "the grid the pilot
  is currently looking at," which is the UTM zone/band covering wherever the aircraft actually is
  right now. Known, accepted limitation (not built): if ownship and the named square sit in
  different UTM zones of the same theatre (only possible in practice for Afghanistan's 3-zone span
  or Kola's 7-zone span), this resolves to the wrong point or fails with "not on this map" even
  though the square is real.~~
- **D8 — snail depth is bounded 1–4 in the command grammar**, even though `dcs_coords.snail`
  itself accepts up to 10. The explore notes and alignment's own "Mark precision" discussion only
  ever talk about depth 1–4; a 5th digit is a grammar non-match (→ "say again"), not a silent
  acceptance of finer precision nobody asked the grammar to support.
- **D9 — "no such mark"/"no such contact" is answered by the handler via `say()`, never by an
  action returning `ok=false`.** `unable(reason)` only ever renders fixed, reason-keyed wording —
  it cannot carry "mark 7". So "does mark N exist" is a plain query action (`mark.exists(index)`,
  always `ok=true`, with a `found: bool` result) that the Lua handler branches on itself, saying
  `"unable, no mark " .. digits(n) .. "."` directly. Off-map and no-waypoints-yet *do* fit the
  fixed-wording path (`"OFF_MAP"` → "Unable, not on this map.", `"NO_WAYPOINTS"` → "Unable, no
  waypoints yet.") since neither needs a number in the sentence.
- **D10 — "from waypoint N" parses but always answers `unable, "NO_WAYPOINTS"`**, deferred to
  `[[BL-B143]]`. The grammar accepts `<origin_kind:mark|waypoint>` so the pilot is never told
  "say again" for a sentence Petrovich understood; `mark.from_waypoint(...)` is a stub action that
  returns `{"ok": false, "reason": "NO_WAYPOINTS"}` unconditionally.

### Co-moving Fields

Not applicable — this feature adds no phase/mode state machine and no `CrewConsole` field written
from two places. Mark writes are one-shot appends through `MissionMemory.append`, which already
owns its own index-minting invariant (store.py's existing Co-moving Fields table, unchanged here).

### Implementation Plan

**Stage 1 (audio-adapter) — two new slot types.**
- `src/rule_patterns.py`: add `distance` (a digit run where **spoken digits concatenate
  positionally into one integer** — "1 5" is the two digits "1" then "5" read as "15", not summed
  and not read as a decimal; "one five" the same, via the existing composed-word digit path; a
  decimal is formed **only** by the literal "." or the spoken word "point" — "3.5" / "three point
  five" is 3.5, distinct from "1 5" = 15 — followed by the literal unit word, one of
  `kilometer(s)`/`kilometre(s)`/`km` for kilometres or `meter(s)`/`metre(s)`/`m` for metres, so
  whatever Whisper emits (full word or the shortened "km"/"m") matches; `"k"` and `"klicks"` are
  **not** accepted unit words — a non-match → "say again", not a silent guess at the unit, since
  neither form appears anywhere in the explore notes or alignment and a wrong unit on a real
  distance is worse than asking again; returns an `int` number of metres, rounded) and
  `snail_digits` (1–4 digits, each 1–9, joined by the literal word "dash"; returns the dash-joined
  `str`, e.g. `"5-1-6"`; a `"0"` digit, a 5th digit, or a missing dash between digits is a
  non-match, not an error). Both added to `SLOT_TYPES`. A max-distance bound is a `tuning.*`
  constant (`MARK_MAX_DISTANCE_M`, Stage 1's own addition — see "Existing constants checked"),
  enforced by the slot's own `consume` rejecting a value above it as a non-match (treated the same
  as any other out-of-range slot value today).
- `body-layer/config/rules/README.md`: document both new slot types in the "Slot types" table,
  stating the concatenation rule for digit-by-digit distance explicitly (it is the one slot in this
  grammar where "the digits spoken" is not "the digits summed").
- Tests: `audio-adapter/tests/test_rule_patterns.py` — `distance` (digit-by-digit "1 5 km" = 15000
  (fifteen kilometres, **not** 1500/1.5 km — concatenation, not decimal), "one five kilometers" =
  15000, "3.5 km" = 3500, "three point five km" = 3500, each accepted unit spelling
  (kilometre/kilometres/km, metre/metres/m) at least once, `"15 klicks"`/`"15 k"` as non-matches,
  above-bound rejection), `snail_digits` (depth 1/2/3/4 accepted, depth 5 and digit "0" both
  non-matches, missing "dash" non-match).

**Stage 2 (body-layer) — `mark` action namespace.**
- `src/rules/actions.py`: new `MarkActionOps` protocol/dataclass of closures (`here`, `target`,
  `from_mark`, `from_waypoint`, `snail`, `exists`) — the same "closure built in `body.py`, held on
  `ActionContext`" shape `request_effector_write` already uses, because the real mission-memory
  write (and the belief-package reads `mark.target`/`mark.from_mark` need) must stay on the
  `belief`/`mission_memory` side of Decision 1's import-direction wall, not inside `rules/`.
  `ActionContext` gains one new optional field, `mark_ops: MarkActionOps | None = None`.
  New `MARK_ACTIONS` tuple + `"mark"` entry in `ACTION_NAMESPACES`:
  - `mark.here() -> {"ok": true, "index": int}`
  - `mark.target() -> {"ok": true, "index": int} | {"ok": false, "reason": "NO_SUCH_CONTACT"}`
  - `mark.exists(index: int) -> {"ok": true, "found": bool}`
  - `mark.from_mark(origin_index: int, bearing_deg: int, distance_m: int) -> {"ok": true, "index":
    int} | {"ok": false, "reason": "OFF_MAP"}` (origin-not-found is checked by the handler via
    `mark.exists` first, per D9 — this action assumes a valid origin)
  - `mark.from_waypoint(...) -> {"ok": false, "reason": "NO_WAYPOINTS"}` always (D10 stub)
  - `mark.snail(letter1: str, letter2: str, digits: str) -> {"ok": true, "index": int} | {"ok":
    false, "reason": "NOT_ON_MAP"}`
- `src/belief/speech.py`: add `"OFF_MAP"`/`"NOT_ON_MAP"`/`"NO_WAYPOINTS"` to the `unable()` reason
  catalogue (`"Unable, not on this map."` for the first two — D7's design collapses "unknown
  square" and "computed point off the map" into the same wording, matching the alignment's own
  accepted answer 3).
- Tests: `tests/test_rule_actions.py` (or wherever `EFFECTOR_ACTIONS` is tested) — each new
  action's param validation (bounds on `bearing_deg`/`distance_m`/`origin_index`, string type on
  `letter1`/`letter2`/`digits`), and that `mark_ops=None` degrades every action to its closed
  failure reason rather than crashing (same posture `request_effector_write=None` already has).

**Stage 3 (body-layer) — PTT-release ownship capture.**
- `src/body.py` / `ConsolePerceptionRunner`: a small bounded ring buffer,
  `ownship_history: deque[tuple[float, float, float]]` (wall-clock `t_wall`, `x`, `z`), appended
  once per poll alongside the existing ownship sample — same shape as `_terrain_sent`'s own ring.
  Depth is a new `tuning.*` constant, `OWNSHIP_HISTORY_DEPTH` (default large enough to cover a
  few seconds of poll-rate samples plus typical recognition latency — size this from the poll
  interval measured elsewhere in `body.py`, not guessed).
  New helper `ownship_at_or_before(t_wall: float) -> tuple[float, float] | None`: the newest sample
  at or before `t_wall`, or the oldest sample if every sample is newer (never fails outright for a
  short history — logs once, same forgiving posture other decay logic in this codebase uses).
- **Threading the PTT-release timestamp through to the handler is the one genuinely new wire.**
  `audio-adapter`'s `TranscriptEvent`/`GET /transcripts/poll` already carries a release wall
  timestamp for the voice-latency log (per `audio-adapter/CLAUDE.md`'s "Voice-latency
  instrumentation" section) — confirm its exact field name and reachability from
  `CrewConsole.handle_transcript`/`handle_command` before writing this stage (quick grep, not an
  Investigator task: it is this project's own wire, already documented). If it is not already
  passed down to `handle_command`'s call site, this stage adds it as a parameter alongside
  `now_sim`, defaulting to `now_sim`-derived wall time for every *other* caller (the `!voice` REPL
  harness, the brain's planted `Mention`), so only a real transcript-driven mark command uses the
  ring-buffer lookup.
  `mark.here()`'s closure uses `ownship_at_or_before(release_t_wall)` instead of
  `runner.enrichment.ownship`'s live sample; `mark.target()` is unaffected (a target's *believed*
  position has its own staleness model already, unrelated to ownship timing).
- Tests: a fake clock driving the ring buffer (oldest/newest/exact-match/empty-buffer lookups),
  and an integration-style test that a mark command whose transcript carries an old release
  timestamp resolves to the *earlier* ownship sample, not the one live at handler time.

**Stage 4 (body-layer) — mark geometry and the write path.**
- `src/mission_memory/marks.py`: `_mark_position` drops its `alt_m` parameter for mark writes —
  every call site passes `y=None` now (D1). Rewrite `mark_here`/`mark_target` to take `x, z`
  (already resolved by the caller, per Stage 3) rather than an `OwnshipState`/`Contact` directly,
  so the same function serves both the live-poll path and the new from-mark/snail paths without
  re-deriving position twice.
- New `src/mission_memory/mark_geometry.py`:
  - `offset_from_mark(origin_x, origin_z, bearing_deg, distance_m, theatre) -> tuple[float, float]
    | None` — `dcs_to_wgs84` → `wgs84_to_utm(zone=None)` (origin's natural zone, D4) → add the
    bearing/distance offset in UTM metres → `utm_to_wgs84` → `wgs84_to_dcs`. `None` if the result
    falls outside the theatre's built-region bounds.
  - `resolve_snail(theatre, letter1, letter2, digits, ownship_x, ownship_z) -> tuple[float, float]
    | None` — per D7 (revised): for every `(zone, band)` pair `THEATRE_PROJECTIONS[theatre]`
    covers, build the full snail reference string for that zone/band, `snail_to_dcs`, bounds-check
    each candidate against the theatre's built-region; zero in-bounds candidates → `None`; one →
    return it; more than one → return the candidate nearest `(ownship_x, ownship_z)`.
  - Both reuse whatever helper Stage 7's bounds check below settles on (one helper, not two
    hand-rolled bbox comparisons).
- **Built-region bounds check**: a small helper, `mission_memory.mark_geometry.point_in_built_
  region(x, z, region) -> bool` or equivalent, built once from `load_only_region`'s existing return
  value (`body.py` already calls this at mission-start/theatre-switch) — do not re-derive theatre
  extent from scratch; reuse the one already-loaded `Region`'s own bounds.
- Tests: **control-point tests** per `world-model/CLAUDE.md`'s own testing rule ("every coordinate
  transform... must have a test against a known control point") — a known mark position, a known
  bearing/distance, and the expected destination computed independently (e.g. by hand against a
  real MGRS/UTM reference, not by re-running this code's own output); same for `resolve_snail`
  against a known snail reference's already-published centre point. Plus: an off-map offset
  returns `None`; a **Caucasus cross-zone case** — a snail square whose two-letter/digit reference
  resolves inside zone 38 (Kutaisi side) while ownship sits in zone 37 (Kobuleti side), asserting
  `resolve_snail` still finds the correct in-bounds candidate even though it is not ownship's own
  zone; and a **Kola duplicate case** — a synthetic or real Kola fixture (or a direct unit test
  against the `(zone, band)` enumeration plus D6's own column-group collision) where two candidate
  zones both land in bounds, asserting the nearer-to-ownship one wins.

**Stage 5 (body-layer + audio-adapter) — the Lua rules, legacy-path removal.**
- `body-layer/config/rules/marks.lua` (new file):
  ```lua
  when.speech("mark_here",
    { "mark here", "mark this position", "remember this location", "mark current position" },
    "always",
    function(s)
      local r = mark.here()
      say("mark " .. digits(r.index) .. ".")
    end)

  when.speech("mark_target", { "mark target", "remember target" }, "always",
    function(s)
      local r = mark.target()
      say("mark " .. digits(r.index) .. ".")
    end)

  when.speech("set_mark_from",
    "set mark from <origin_kind:mark|waypoint> <origin_index:quantity> " ..
    "<anchor:heading|bearing> <bearing_deg:heading>, <distance:distance>",
    "always",
    function(s)
      if s.origin_kind == "waypoint" then
        local r = mark.from_waypoint(s.origin_index)
        return
      end
      local e = mark.exists(s.origin_index)
      if not e.found then
        say("unable, no mark " .. digits(s.origin_index) .. ".")
        return
      end
      local r = mark.from_mark(s.origin_index, s.bearing_deg, s.distance)
      say("mark " .. digits(r.index) .. ".")
    end)

  when.speech("set_mark_snail",
    "set mark snail <letter1:alpha|bravo|...|zulu> <letter2:alpha|...|zulu> <digits:snail_digits>",
    "always",
    function(s)
      local r = mark.snail(s.letter1, s.letter2, s.digits)
      say("mark " .. digits(r.index) .. ".")
    end)
  ```
  (Illustrative — the real phonetic-alphabet word-set is 26 alternatives spelled out once;
  `unable(...)` calls on the `ok=false` action results are automatic per `engine.py`'s existing
  dispatch, D9's `mark.exists` branch is the one place a handler must speak dynamically instead.)
- `src/body.py`: remove `_mark_here_fn`/`_mark_target_fn` and their wiring; build the new
  `MarkActionOps` closures once (same place `request_effector_write` is built) over
  `MissionMemory`/`ConsolePerceptionRunner`/the Stage 3 ring buffer.
- `src/belief/crew_console.py`: remove `mark_here_fn`/`mark_target_fn` fields, `_handle_mark_here`,
  `_handle_mark_target`, and the `"mark_here"`/`"mark_target"` branches in the token dispatcher
  (mirrors how `turn_heading_relative` left this dispatcher in `[[BL-17]]` Stage 2 — grep
  `handle_command`'s token `elif` chain for every remaining reference before deleting).
- `audio-adapter/src/vocabulary.py`: remove `"mark_here"`/`"mark_target"` from `TOKENS`/`PHRASES`
  (same migration `turn_heading_relative` already went through) — **grep every call site**:
  `tests/test_vocabulary.py`, `tests/test_command_matcher.py`/`test_command_matcher_rules.py`
  (any fixture asserting these as legacy matches), `FREE_SPEECH_GUARD` (unaffected, but re-run the
  collision check since the rule set changed), and `recognised_words()`'s prompt-coverage test.
- Run `tools/check_rules.py` (standalone, then against a live adapter) before committing — the
  same gate every rule-file change goes through; record the real collision-check outcome for the
  26-word phonetic-alphabet word-set (a large word-set is new territory for the collision check's
  own sample generation — check it does not time out or explode `O(n²)`, see Risk R2 below).
- Tests: `tests/test_rules_api.py`/`test_command_matcher_rules.py` extended for the four new rule
  ids; a full round-trip test per command form (happy path, origin-not-found, off-map, malformed
  input → say-again) against a real `TTSAdapterServer` + rule-pushed body-layer pair, mirroring
  existing `flight.lua` acceptance tests.

**Stage 6 (docs + roadmap).**
- `body-layer/ROADMAP/BL-19.md`: supersede the "offset mark sits on the ground" line per
  `docs/PROCESS.md`'s "Superseding a decision" convention (numbered, pointer to this plan's D1,
  original line kept with a strikethrough/pointer, never deleted).
- `body-layer/config/rules/README.md`: the "A rule" example already shows `mark_here`'s
  multi-pattern shape; add the `mark.*` namespace to the "Actions" table.

### Risks & Unknowns

- **R1 (Stage 3, the real risk in this plan)** — whether the PTT-release wall timestamp is
  actually reachable at `handle_command`'s call site today, or needs a new parameter threaded
  through several layers (`AudioAdapterClient.get_transcripts()` → `CrewConsole.
  handle_transcript` → `handle_command`). Scope this exactly before starting Stage 3; if it is a
  deeper wire than expected, split Stage 3 into its own pass rather than absorbing the overrun into
  Stage 4/5.
- **R2** — the 26-word phonetic-alphabet word-set is far larger than any existing word-set slot
  (today's largest is `left|right`). `rule_patterns.generate_samples`'s own collision-check sample
  generation and `_perturbed_sample`'s near-miss probing are `O(n²)` over rules already (flagged as
  a MONITOR by `plan-multi-pattern.md`'s own R2) — a 26-alternative word-set inside one rule's
  pattern could multiply that rule's own sample count materially. Measure at Stage 5's
  `check_rules.py` run; if it is slow, the fallback is a dedicated `SlotType` (e.g. `phonetic_
  letter`) using the same fuzzy-plus-near-tie machinery `WordSetElement` already has (the module's
  own E12 note names this as the sanctioned extension point) rather than a 26-way inline word-set.
- **R3 (shrunk by D7's revision)** — the only remaining gap is a genuine ambiguity: two different
  zone/band candidates for the same spoken letters+digits both land inside the theatre's built
  region and are roughly equidistant from ownship, so "nearest wins" picks one arbitrarily close to
  the wrong one. D6 found this reachable only on Kola (zones 32/38 collide in both column-group and
  row-letter parity); not reachable on Syria, Afghanistan or Caucasus, where at most one candidate
  is ever in bounds. Accepted for v1 on Kola specifically — flag to the user if BL-19 is flown
  there and a snail mark lands somewhere unexpected.
- **R4** — `distance`'s decimal grammar ("three point five", "3.5") is new parsing territory for
  this grammar (every existing numeric slot is pure digits). Get this reviewed carefully for
  ambiguity against ordinary speech containing "point" in a non-numeric sense — run the
  free-speech-guard check specifically against sentences containing "point" before accepting Stage
  1.
- **R5** — `MAX_TERRAIN_POINTS`-style silent coarsening has no analogue here, but a *very* large
  `distance_m` (e.g. a misheard huge digit run) chained from an already-offset mark could walk
  arbitrarily far from the theatre; `MARK_MAX_DISTANCE_M` (Stage 1) bounds one hop, but chained
  marks ("mark 5 from mark 4, mark 6 from mark 5, ...") are not bounded in aggregate. Not fixed
  here — the off-map check (D7-adjacent bounds check in Stage 4) is the actual backstop; flagged so
  it is not mistaken for unbounded-but-safe.

### Decisions Requiring User Input

**Answered 2026-12-11 (user, verbatim): "otherwise as recommended"** — U26 and U27 both resolved
to their recommendations below; D7's zone-resolution question was separately resolved by the
main loop's own recommendation (accepted), see D7 (REVISED) above.

- **U26: Should `mark_target`'s selected-target resolution keep exactly today's rule ("the
  currently selected attack-run target", via the same helper `_handle_mark_target` already
  uses), with no new pronoun/referent handling?** Answered: yes — nothing in the explore notes or
  alignment asks for anything else, and `[[BL-B102]]`'s referent slot ("mark it"/"mark that")
  already covers the pronoun case separately.
- **U27: `MARK_MAX_DISTANCE_M` (Stage 1's new tunable) — what ceiling?** Answered: 1,000,000 m —
  the real backstop is the off-map bounds check (D7/Stage 4) and this constant exists only to keep
  a misheard huge digit run from doing unbounded arithmetic before that check runs, not to express
  a real distance limit. A distance above this ceiling is a grammar non-match (→ "say again").

(D6's finding is a finding, not an open question. D7's Kola-duplicate ambiguity, R3, remains an
accepted v1 limitation, not blocking this plan.)

- **U28 (user direction, 2026-12-11, verbatim, settling Stage 3/R1):** *"use 'close enough'.
  Timestamp of the transmission, etc. If it's a few seconds off, that's ok."* Given mid-Stage-3,
  after confirming `t_ptt_release_wall` reaches `POST /transcribe` but was never carried onto
  `TranscriptEvent`/`GET /transcripts/poll` at all (R1's own scoped-before-starting question).
  Answered: thread it through anyway (now that it exists, it is the most accurate signal
  available), but **do not treat its absence as a reason to fall back straight to the live
  sample** — pick the nearest available timestamp in order: the capture side's own
  `t_ptt_release_wall` when the clip carried one; otherwise `t_wall` (recognition-receipt time,
  "the timestamp of the transmission" in the user's own words, since every real transcript always
  carries it); only for a non-voice `handle_command` caller (REPL, brain `Mention`, F10-era/
  confirm-band affirm) does `mark.here()` fall back to the live sample at command-handling time —
  the third link in the same chain, not a special case. Implemented in `body._poll_transcripts`
  (the fallback computation) and `CrewConsole.ptt_release_wall`'s own field docstring (the chain,
  spelled out for the next reader).

### Amendment 1 (user review, 2026-12-11)

The user reviewed this plan and gave three pieces of direction, applied above in place (Stage 1,
D7, Stage 4, the Mermaid diagram, R3, U26, U27). Recorded verbatim:

1. **Distance semantics.** *"`"Set mark from mark 3 bearing 045, 1 5 km"` -> "1 5 kilometers" is
   15 km, not 1.5 km. "1 point 5 kilometers" or "1.5 kilometers" is 1.5 km. Whisper/matcher may
   shorten "kilometer(s)" to "km"."* — digit-by-digit digits concatenate into one number ("1 5 km"
   = 15,000 m); only "point"/"." makes a decimal. Applied to Stage 1's slot description and its
   test list (Stage 1 above), which previously read "1 5 km" as 1500 (wrong on both counts: wrong
   by the user's correction, and inconsistent with the slot's own stated digit-by-digit behaviour).
   The unit word accepts kilometer/kilometers/kilometre/kilometres/km and meter/meters/metre/metres/m;
   "k"/"klicks" are explicitly excluded (non-match → say again), since neither is attested anywhere
   in the explore notes or alignment. The alignment note's own "Player should use '1 5 km'" line
   (`alignment.md`, Answers section) was checked and does not misstate a numeric value — no edit
   needed there.
2. **Snail zone resolution.** Main loop's recommendation, accepted by the user ("otherwise as
   recommended"): the Caucasus 37/38 boundary at 42°E runs between Kobuleti and Kutaisi, so
   "ownship's own zone" (the plan's original D7) fails for a pilot at Kobuleti naming a square near
   Kutaisi. New rule: try the two-letter square in every `(zone, band)` the loaded theatre covers;
   keep the candidates whose cell centre lands inside this theatre's built region; none →
   "unable, not on this map"; one → it; several (only possible on Kola, per D6) → the one nearest
   ownship. D7 revised in place above (original struck, not deleted, per `docs/PROCESS.md`
   "Superseding a decision"); Stage 4's `resolve_snail`, its tests (Caucasus cross-zone case, Kola
   duplicate case), the Design Overview Mermaid's G4 node, and R3 all updated to match — R3 shrinks
   to the genuine Kola-only ambiguity rather than every multi-zone theatre.
3. **U26 answered**: keep `mark_target`'s existing target rule (as recommended). **U27 answered**:
   `MARK_MAX_DISTANCE_M` = 1,000,000 m (as recommended); above it → "say again" (grammar
   non-match, not "unable" — the distance slot simply fails to match, same posture as any other
   out-of-range slot value).

Every other decision in this plan is unchanged by this review.

### Amendment 2 (user direction, 2026-12-11, two fix-round defects)

The implementation's own fix round surfaced two real defects (not scope additions) against this
plan's own Amendment 1. User direction, verbatim:

> *"1 - fix.*
> *2 - there's already code that expects heading to be three digits, right? use that. Comma not
> needed. Then "set mark from mark 3 bearing 0 1 5 1 5 km" = bearing 015 deg from mark 3 distance
> 15 km. alternatively "distance" as key word before distance."*

**Fix 1 — the decimal point was never reachable at all.** Amendment 1's own "1 5 km" = 15,000 m /
"1.5 km" = 1,500 m distinction turned out to only work for the spoken word "point" —
`vocabulary.normalize_for_match` stripped every literal "." before `rule_patterns._consume_distance`
ever saw the words, so "1.5 kilometers" silently read as digit-by-digit "15" (the *wrong* value,
opposite of the user's own rule), not merely as a documented gap. Fixed in
`normalize_for_match` itself: a genuine `digits.digits` run — exactly one dot, not chained to
another dot on either side — is rewritten to the word "point" before the general punctuation strip
runs. The "not chained" qualifier is load-bearing: this module's own pre-existing convention writes
a spoken bearing "one eight zero" back as "1.8.0" in some transcripts, and that chain must still
read as three digits, not a decimal followed by garbage — proved by a dedicated regression test,
not assumed (`TestDistanceSlot.test_a_dotted_bearing_chain_is_not_mistaken_for_a_decimal`,
`test_vocabulary.py`'s own pre-existing "1.8.0" case unaffected).

**Fix 2 — a bearing immediately followed by a distance digit run, with no separator, could never
match.** `<bearing_deg:heading>`'s exact-3-digit grammar and `<distance:distance>`'s digit-by-digit
grammar are both pure digit runs; with nothing between them the heading slot's old
greedy-then-reject shape over-consumed into one 4+-digit run and failed outright, for *every* digit
grouping Whisper might emit ("0 1 5 1 5 km", "015 15 km", "01515 km", "015 1.5 km"). Per the user's
own hint — the shipped `heading` slot's grammar already *is* "exactly three digits"; the fix is to
make `_consume_heading` take only its first three and hand the rest back, not to build a second
mechanism. `_consume_heading` (`rule_patterns.py`) now gathers the whole contiguous digit run
itself (mirroring `_consume_digit_run`'s own walk, homophones included), reads its first three
characters as the heading value, and — when those three characters end inside a longer merged
numeral word ("01515" as one word) — splices that word's remaining digits back into the match's own
word list as individual single-character tokens, positioned for whatever element comes next.

A tried alternative — widening `vocabulary.normalize_for_match`'s existing bearing-digit-explosion
(which already turns "180" into "one eight zero" after the literal word "bearing") to also fire
after "heading" — was reverted: it changes the word *count* downstream of any "heading"/"bearing"
occurrence, which the **legacy** phrase-fuzzy matcher (`command_matcher._match_legacy`) scores
independently of this grammar, and it made a bare "heading 315" with no verb wrongly resolve to the
legacy `scan_bearing_deg` token (caught by `test_flight_rules_matching.py`'s own
`test_heading_alone_without_the_verb_does_not_match`, a real regression, not a hypothetical one).
`normalize_for_match`'s own explosion trigger therefore stays scoped to "bearing" only, exactly as
before; `_consume_heading`'s character-level split needs no help from it and works identically
whether or not that explosion happened to run.

A second, structural fix was needed alongside it: `_consume_heading`'s mid-match splice mutates its
own word list, and both `rule_patterns.match_rule_with_ratio` (several patterns of one rule) and
`command_matcher._match_rules` (every rule, one transcript) call `match_pattern_with_ratio`
repeatedly against the *same* word-list object. `match_pattern_with_ratio` now matches against a
private copy of that list, so a splice from one pattern attempt can never leak into the next.

**`set_mark_from` ships two patterns, not one** (`config/rules/marks.lua`), matching the user's own
"alternatively 'distance' as key word" wording: the literal "distance" between the bearing and the
distance digits stays the primary, and a second pattern drops it for the no-separator case Fix 2
now resolves correctly. The user's own comma ("bearing 045, 1 5 km") is still not built — Stage 5's
original note on why a literal "," can never match a real transcript stands unchanged.

Every other decision in this plan is unchanged by this round.
