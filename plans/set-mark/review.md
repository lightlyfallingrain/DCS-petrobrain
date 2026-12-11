Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

### Review Summary

Reviewed `feature/bl19-set-mark` at `4db7ef8e` (both implementation rounds) against
`plans/set-mark/plan.md` (incl. Amendments 1/2), `plans/set-mark/alignment.md`, root `CLAUDE.md`,
`body-layer/CLAUDE.md`, `audio-adapter/CLAUDE.md`. Full read of plan/alignment/implementation and
the actual diff for every touched file in `audio-adapter/src`, `body-layer/src/rules/actions.py`,
`body-layer/src/mission_memory/*`, `body-layer/src/body.py`'s mark-related hunks,
`body-layer/src/belief/crew_console.py`'s mark-related hunks, and `config/rules/marks.lua`. Ran
`ruff format --check`/`ruff check`/`mypy src` in both subprojects (clean, matches the report),
`fast-tests.sh` in both (body-layer 3386 passed/4 xfailed, audio-adapter 566 passed/2 skipped —
exact match to implementation.md's numbers), `tools/check_rules.py` (`ok: 4 rule file(s) checked`),
and the accepted-items ledger.

One required fix is a genuine correctness gap in the shipped code (not a documentation nit): D7's
revised snail-resolution design is **"every (zone, band) pair the loaded theatre covers"**, but
`resolve_snail` only enumerates zone, holding band fixed to ownship's own — and the premise given
for that narrowing ("these theatres each span well under one 8-degree MGRS band") is false for
Afghanistan, confirmed by computation below. The rest of the feature is solid: grammar fixes
(Amendment 2) are correctly reasoned and tested, mutation-safety of the heading-slot splice is
handled correctly, no-omniscience/import-direction/sane-values invariants hold, and every departure
from the plan is flagged rather than silently absorbed.

### Required Fixes

1. **`resolve_snail` does not actually enumerate "every (zone, band) pair," only every zone at a
   band fixed to ownship's current position — and Afghanistan genuinely spans two MGRS bands, so
   this is a real false negative, not a documented limitation.**
   `body-layer/src/mission_memory/mark_geometry.py:102-109`'s docstring states: *"the band is the
   one ownship's own current position resolves to... since these theatres each span well under one
   8-degree MGRS band (D6's own finding); only the zone genuinely varies."* D6's table (plan.md,
   the computation it actually ran) only checked the **column-letter group** collision, never band.
   I computed MGRS directly against the already-published Afghanistan bound
   (`world-model/research/2026-10-04-multi-theatre-afghanistan-caucasus-recon.md`: lat
   29.7358–38.4958) using this repo's own `dcs_coords.mgrs.wgs84_to_mgrs`:

   ```
   29.74°N -> 41R / 42R / 43R      38.49°N -> 41S / 42S / 43S
   ```

   Afghanistan's own built region spans band **R** (24–32°N) and band **S** (32–40°N), split
   right around 32°N — not "well under one band." A pilot in southern Afghanistan (band R) naming
   a snail square in northern Afghanistan (band S), or vice versa, gets the band wrong for every
   zone candidate `resolve_snail` tries, so the real square is never a bounds-check hit and
   Petrovich answers "unable, not on this map" for a square that is real and on this map — exactly
   the player-facing failure D7's own revision (Amendment 1) was written to close for the
   zone-crossing case, left open here for the band-crossing case. (Caucasus and Kola's bands were
   checked too, via the same published bounds + `wgs84_to_mgrs` — Caucasus 40.83–45.71°N is
   entirely band T, Kola 64.12–71.02°N is entirely band W, so neither theatre is at risk; this is
   specific to Afghanistan.)

   No test in `test_mission_memory_mark_geometry.py` exercises a cross-band case (only the Caucasus
   cross-*zone* case and the Kola duplicate-*zone* case are built) — this is the same shape of gap
   the plan's own "Checking by mutation" habit would have caught: drop the band-fixing assumption
   and nothing in the suite objects.

   Fix: enumerate `(zone, band)` pairs per theatre as D7 (REVISED) actually specifies — either a
   small per-theatre band list alongside `_THEATRE_UTM_ZONES` (Afghanistan: `R`, `S`), or derive
   both axes from each candidate zone's own projected latitude rather than reusing ownship's band
   for every zone. Add an Afghanistan cross-band control-point test alongside the existing
   Caucasus cross-zone one.

2. **`body-layer/CLAUDE.md`'s "Every positional readback is deferred... `mark_target`..." paragraph
   is now false, and nothing in this branch's diff or Stage 6 touches it.** The Lua-rule dispatch
   path has no equivalent to `_speak_or_defer` (confirmed, and deliberately pinned by
   `test_mark_rule_dispatch_is_not_deferred_by_the_busy_channel`, flagged honestly in
   implementation.md's "Known gaps" as a real behaviour change, not hidden). That is the right way
   to *surface* a gap, but the always-loaded doc that states the old invariant by name
   (`mark_target`) was not updated to match — a future reader of `body-layer/CLAUDE.md` is told
   something the code no longer does, with no pointer to where it changed, which is exactly the
   failure `docs/PROCESS.md`'s "superseding a decision" convention exists to prevent (the same
   convention Stage 6 already applied correctly to `BL-19.md`'s own stale line). Fix: strike
   `mark_target` from that paragraph (or the whole paragraph's claim about it), with a pointer to
   this plan/this known-gap note — numbered, not silently deleted, per that same convention. This
   is a documentation fix, not a behaviour fix; whether to actually restore deferred-readback
   behaviour for the Lua-rule path is a separate, legitimately-deferred decision, but the doc must
   stop asserting the old behaviour exists.

3. **Mechanical ledger gap: U27 is never named in `implementation.md`.**
   `.claude/scripts/accepted-items-ledger.sh plans/set-mark` reports it. The constant is in fact
   built (`MARK_MAX_DISTANCE_M = 1_000_000` in `rule_patterns.py`, matching U27's answer exactly),
   and the implementer's own "Departures" §3 discusses the constant — it just never writes the
   literal "U27" the ledger looks for. One-line fix: add "(U27)" to that departure's own sentence,
   so a later reader does not have to re-derive that this was the accepted-value item rather than
   a self-invented ceiling.

### Optional Refinements

- `audio-adapter`'s `MARK_MAX_DISTANCE_M` and `body-layer`'s mark-offset bounds
  (`ActionParam(name="distance_m", ...)`) are two independently-declared ceilings for the same
  real-world quantity, at two very different orders of magnitude (1,000,000 m at the grammar vs.
  whatever generous bound `from_mark`'s own `ActionParam` carries). Not a defect — the plan's own
  "never domain-tight" posture for action params is explicit and the off-map check is the real
  backstop either way — but a one-line cross-reference comment on the `ActionParam` bound pointing
  at `MARK_MAX_DISTANCE_M` (the way the module comment already points the other way) would save a
  future reader from wondering why they disagree. (Optional.)
- `resolve_snail`'s candidate loop tries every zone in `_THEATRE_UTM_ZONES[theatre]` even for
  Syria/Caucasus/Kola where (per D6) at most one or two are ever reachable — negligible cost at
  mark-command rates (not a hot path; nowhere near `match_pattern_with_ratio`'s per-transcript
  copy, which I checked and is correctly scoped — see below), not worth special-casing. (Optional,
  no action needed.)

### Notes on specific risk areas named in the brief (no issue found)

- **`normalize_for_match`'s decimal rewrite** (`vocabulary.py:938`,
  `(?<!\d\.)(\d+)\.(\d+)(?!\.\d)` → `"\1 point \2"`): traced by hand against both the "3.5" and
  "1.8.0" cases the docstring claims; the lookaround correctly blocks a match at either dot of a
  three-part chain (both the lookbehind and lookahead fail for the chained case), and the
  regression test (`test_a_dotted_bearing_chain_is_not_mistaken_for_a_decimal`) exercises exactly
  that. No ambiguity found against the existing bearing-digit-explosion path, which is unchanged
  and un-widened as documented.
- **`_consume_heading`'s mid-match splice** (`rule_patterns.py:542-617`): mutates the caller's own
  `words` list via a slice-assignment splice. Confirmed `match_pattern_with_ratio` (the one caller
  both `match_rule_with_ratio` and `command_matcher._match_rules` go through) copies the list
  before matching (`local_words = list(words)`), so a splice from one failed/successful pattern
  attempt cannot leak into the next attempt against the same transcript. This is the right fix at
  the right level (one copy in the shared entry point, not per-slot-type defensive copying).
- **`match_pattern_with_ratio`'s per-call list copy**: `list(words)` on every pattern attempt,
  across every rule and every pattern of a multi-pattern rule, per transcript. For realistic word
  counts (single-digit to low-teens) and rule counts, this is immaterial — nowhere near a
  per-poll or per-frame hot path (`CLAUDE.md`'s performance-reviewer cadence is per-batch, not
  per-stage, and this is not the shape of change that needs an early pass). No action needed.
- **Marks with no altitude (D1) across consumers**: grepped every reader of `EntryPosition.y` in
  `body-layer/src` outside tests — only `entries.py`'s own `to_dict` serializer touches it
  (`"y": pos.y`), which passes `None` through untouched. No downstream arithmetic on a mark's `y`
  exists yet (no "scan near mark N" consumer is built), so `y=None` cannot currently produce a NaN/
  crash/silently-wrong value anywhere. Consistent with "sane values, always": nothing downstream
  manufactures an implausible number from the absent field.
- **Departures (referent action, optional "distance" keyword, non-tuning constant)**: each is
  flagged in implementation.md with a concrete reason, matches what I'd expect given U26/Amendment
  2, and is exercised by a named test. `mark.target_referent`'s wiring through the brain's own
  `_handle_brain_command`/`_referent_memory` path (pre-existing BL-B102 mechanism, not new) is
  correct — `descriptor`/`clock` are both optional `ActionParam`s, so a brain-issued `mark_target`
  with only `{"referent": True}` degrades to `None`/`None` rather than crashing.
- **`BRAIN_COMMANDS` allowlist**: `mark_here`/`mark_target` remain listed and still resolve,
  because the Lua rule ids are named identically to the old token names and dispatch through
  `handle_command`'s `elif token in self.enabled_rule_ids` branch — confirmed this is not an
  accidental coincidence but the intended mechanism (same token name reused as rule id).
- **Legacy vocabulary removal**: grepped every surviving `mark_here_fn`/`mark_target_fn`/
  `_handle_mark_here`/`_handle_mark_target` reference in `body-layer/src` — all are either
  historical-precedent comments explaining *why* the new code is shaped the way it is (added by
  this diff deliberately, referencing the retired functions by name as lineage, the same pattern
  `BL-B79.md`/`tool_api.py`/`mission_memory/tools.py` already used before this plan) or inside
  other plans'/roadmap's own historical record. No live call site remains.

### Verdict
NEEDS REVISION

Required Fix 1 is a genuine correctness gap (not cosmetic) that will produce a wrong "unable, not
on this map" for real Afghanistan flights crossing the R/S band boundary — the exact class of bug
D7's own revision exists to prevent, just not closed all the way. Required Fixes 2/3 are small
(a CLAUDE.md doc correction and a one-line implementation.md cross-reference) and can go in the
same fix round.

### Review Confidence
Full read of plan/alignment/implementation.md and the real diff for every file the brief named;
ran every check named in the brief (ruff/mypy/pytest in both subprojects, `check_rules.py`
standalone, the accepted-items ledger) rather than trusting the implementer's own report numbers —
they matched. The Afghanistan band finding was verified by direct computation against this repo's
own `dcs_coords.mgrs.wgs84_to_mgrs`, not assumed.

---

## Fix-round review (`1a754ccc`, diff `fff2a9f7..1a754ccc`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

Checked all three Required Fixes against the actual diff (`body-layer/CLAUDE.md`,
`body-layer/src/mission_memory/mark_geometry.py`,
`body-layer/tests/test_mission_memory_mark_geometry.py`, `plans/set-mark/implementation.md`), not
just the implementer's own account of them.

**Fix 1 (band-crossing `resolve_snail`).** The code now tries the union of ownship's own
dynamically computed band and every band `_THEATRE_MGRS_BANDS[theatre]` names, both directions
verified against the two new Afghanistan tests, and the Caucasus cross-zone / Kola duplicate-zone
control fixtures stay green. The design question posed in the brief — a hand-written per-theatre
band table vs. deriving bands from each theatre's own registered bounds — resolves in favour of
**the hand table as written, no further change required**, for two concrete reasons rather than
stylistic preference:

- **No "registered bounds" object exists to derive from.** I grepped for one
  (`THEATRE_PROJECTIONS`, any `*BOUNDS*`/`*bounding*` structure in `dcs-coords/src`,
  `body-layer/src`, `world-model/src`) and found none that carries a theatre's real WGS84
  footprint — `THEATRE_PROJECTIONS` is a Transverse Mercator *fit*, already deliberately
  disclaimed by this same module's own docstring as "a different thing" from real geographic
  span, for exactly the reason D4 vs. D6 split them. The only thing resembling live bounds at
  `resolve_snail`'s call site is the `region: Region` parameter — but that is the world-model's
  **built** extent (a box in DCS metres the tool actually constructed, synthetic and arbitrary in
  every test via `_huge_region`), not the theatre's real geographic span; deriving band from it
  would make the Afghanistan tests fail on their own synthetic region and would be wrong in
  production whenever the built region does not reach a theatre's full real extent. There is
  nothing live to derive from that would be *more* correct than the published bound this table
  already cites.
- **It matches the existing, already-reviewed pattern exactly** — same module, same docstring
  shape, same cited sources (`world-model/research/2026-10-04-...`,
  `2026-09-05-...`, `2026-10-05-...`), computed the same way (`wgs84_to_mgrs` against the
  published bbox) `_THEATRE_UTM_ZONES` already uses one table over for zone. A second hand table
  beside the first is not a new mechanism (root `CLAUDE.md`, "Do not reinvent the wheel") — it is
  the same one, applied to the other MGRS axis, and the comment traces its own derivation and
  cites the review that required it.

  **Optional, not blocking**: the real staleness risk is that *two* hand-typed tables now derive
  from the same four published bboxes, so a theatre bound revision has two places to update
  instead of one. A future `_THEATRE_WGS84_BOUNDS: dict[str, tuple[float, float, float, float]]`
  (one bbox per theatre) with both `_THEATRE_UTM_ZONES`-equivalent and `_THEATRE_MGRS_BANDS`
  derived from it at import time would close that for good — worth a backlog line, not worth
  doing in this fix round.

  **Required, not optional — Syria needs its own cross-band test.** The implementer's own
  "Review-fix round" note in `implementation.md` says Syria was **independently confirmed** to
  cross the same R/S boundary (lat 31.194762–37.999037) — not a hypothetical, a verified-true
  defect of the exact same shape the Afghanistan tests were written to pin. `_THEATRE_MGRS_BANDS`
  already carries `"Syria": ("R", "S")`, so the *code* fix covers it — but
  `test_mission_memory_mark_geometry.py` has no cross-band test for Syria, only a same-band one
  (line ~123). Syria is this project's most-flown theatre by fixture weight elsewhere in the
  suite; shipping a confirmed-real fix for it with zero regression coverage, while Afghanistan
  (discovered second-hand, from the review) gets two, is the gap this role's own "verify by
  mutation, per entry, not per set" habit exists to catch — dropping `"Syria"` from
  `_THEATRE_MGRS_BANDS` right now and re-running the suite would not fail a single test. **Fix**:
  add at least one Syria cross-band test mirroring the two Afghanistan ones (one direction is
  enough to pin the Syria entry specifically; both, matching Afghanistan's own pattern, is better
  and cheap given the fixture helper already exists).

**Fix 2 (`body-layer/CLAUDE.md` stale `mark_target` claim).** Correctly struck via the project's
own `~~strikethrough~~` + "superseded `<date>`" convention (`docs/PROCESS.md`), with a pointer to
this plan and this review's own Required Fix 2 — not a silent delete, and consistent with the
same convention `BL-19.md`'s own Stage 5 already used. Confirmed `test_mark_rule_dispatch_is_not_
deferred_by_the_busy_channel` exists in `test_crew_console_mission_memory.py` and pins the claim
the doc now makes.

**Fix 3 (U27 ledger gap).** `implementation.md` line 92 now reads "...is the accepted-value item
(U27)..."; ran `.claude/scripts/accepted-items-ledger.sh plans/set-mark` directly — it reports
U26, U27, U28, matching the implementer's own report exactly.

**Checks run directly** (not trusting the implementer's report): `ruff format --check` (254 files
already formatted), `ruff check` (all checks passed), `cd body-layer && .venv/bin/mypy src`
(103 source files, clean), `.claude/scripts/fast-tests.sh body-layer` (3394 passed, 4 xfailed —
exact match), `tools/check_rules.py` (`ok: 4 rule file(s) checked` — exact match; audio-adapter's
own venv is absent in this worktree so its wording check is skipped with a warning, same as the
implementer's own report, which stated audio-adapter was untouched this round).

### Fix-round verdict
REQUIRED FIXES — one new, small item: a Syria cross-band regression test
(`test_mission_memory_mark_geometry.py`), mirroring the two Afghanistan tests already added. The
band-crossing logic itself, the CLAUDE.md correction, and the ledger fix are all correct and need
no further change. The band-table-vs-derive-from-bounds design question is resolved: keep the hand
table as written; the "shared bbox" idea above is optional backlog, not a blocker.
