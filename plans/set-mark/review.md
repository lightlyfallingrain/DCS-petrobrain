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

### Fix-round 2–3 review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

Reviewed `6e0cf042..8b939f03` (branch `feature/bl19-set-mark`; two code-bearing commits,
`138e4bf7` round 2 and `8b939f03` round 3 — the Performance Reviewer/Security report commits in
between carry no code), against `plans/set-mark/implementation.md`'s "Review-fix round 2" and
"Review-fix round 3" sections, this file's own prior Fix 1 (Syria cross-band gap), and
`[[BL-B156]]` (`plans/set-mark/security.md`).

**Round 2 (Syria cross-band, this role's own required fix).** Confirmed by direct mutation, not
by reading: dropped `"Syria"` from `_THEATRE_MGRS_BANDS` in `mark_geometry.py`, ran
`test_resolve_snail_syria_cross_band_case_south_to_north`/`_north_to_south` — both fail (one on a
~2,000 km-off wrong value, the other on `None`) — then restored the file and confirmed the
restored `shasum` (`ef1792fca8f9e5235e4e990ba7581245654bace8`) matches the pre-edit copy exactly.
The two new tests are real regression coverage for a genuine, independently-confirmed Syria
defect, not decorative.

**Round 3, Fix A (`[[BL-B156]]`).** Read `offset_from_mark`'s diff directly: the two new
`math.isfinite` checks sit exactly where the backlog item's own suggested fix named them (on the
UTM-offset intermediate before `utm_to_wgs84`, and on `new_lat`/`new_lon` before `wgs84_to_dcs`),
and the origin's `wgs84_to_mgrs` call is now wrapped in the same `try/except ValueError` pattern
the function's other two coordinate calls already used — closing the one of three unguarded sites
the backlog item named that wasn't already behind a `try`. This is exactly the "Sane values,
always" rule (root `CLAUDE.md`): a NaN/Inf intermediate is now rejected at the point it is
produced, not by accident of an unrelated downstream comparison. The five new tests
(`test_point_in_built_region_rejects_nan_and_inf`,
`test_offset_from_mark_{nan,inf}_distance_returns_none_not_raise`,
`test_offset_from_mark_at_voice_ceiling_stays_finite`,
`test_offset_from_mark_far_over_the_ceiling_returns_none_not_raise`) each pin one of these sites
directly, including the "ceiling still produces a normal result" case that confirms the guard
isn't accidentally rejecting legitimate input. `distance_m`'s `ActionParam` ceiling moving from
100,000,000 m to 1,000,000 m is a genuine tightening to the real reachable value, and the comment
at the declaration correctly discloses the deliberate cross-subproject literal duplication (no
sanctioned in-process import exists between audio-adapter and body-layer) and names both sides
that must stay matched (`[[BL-B156]]`/U27). Grepped `rule_patterns.py` directly:
`MARK_MAX_DISTANCE_M: Final[int] = 1_000_000` — matches.

**Round 3, Fix B (Afghanistan mutation gap).** Confirmed by direct mutation, independently: popped
`"Afghanistan"` from `_THEATRE_MGRS_BANDS`, ran both reworked Afghanistan cross-band tests — both
now fail (one on a ~2,000 km-off wrong value, the other on `None`), where they previously passed
unchanged under this same mutation (this role did not re-check that claim before this round, only
trusted the implementer's own report of it last round; it is correct) — then restored the file
and confirmed the restored `shasum` matches. The south-to-north widening (30.0/34.0 ->
30.0/38.0 °N, both inside Afghanistan's own real 29.7358–38.4958 extent) is a clean fix: it is a
real in-map pilot scenario and now actually exercises the table entry.

**The north-to-south case needs a closer look — this is the one the brief specifically flagged.**
The reworked fixture's target sits at 24.5 °N, which is outside Afghanistan's real registered
extent (29.7358–38.4958), paired with a tightly-sized 100 km region around that off-map target
instead of the file's usual ownship-centred region. I confirmed directly (sweeping real
in-extent pairings by hand) that implementation.md's own claim holds: no latitude pair both inside
Afghanistan's real extent is far enough from band S's cycle-approximation midpoint (36 °N) to
break `mgrs_to_wgs84`'s cycle heuristic in this direction — so **within the real, in-game map, this
direction's cross-band resolution is already correct regardless of whether `"Afghanistan"` is in
the table at all.** The test as written proves the mutation is caught; it does not, and cannot,
prove a pilot would ever hit a real failure here, because the failure mode itself doesn't exist
inside the real map for this direction. That is a materially different claim from the
south-to-north fix, and from Syria's own north-to-south test (same shape, but Syria's real extent
is `31.194762–37.999037` — I did not re-sweep whether an in-extent pairing exists for Syria in this
direction; the implementer's note for Syria gives the same "other disambiguation rule starts
preferring the wrong cycle" reason, not "no in-extent pair exists at all," so the two off-map
fixtures may not be interchangeable in what they're actually proving).

This is not a required fix: it is disclosed in full in both `implementation.md` and the test's own
docstring, not hidden behind a passing assertion, and the artificial region (tightly sized around
an off-map point, rather than this file's usual ownship-centred box) could not occur from a real
built-region/mark combination in play — so the test does not create false confidence about
in-flight behaviour, only about what the regression suite's green run means for this one test.

**Optional refinement** — the docstring already says "theatre=... only selects the projection fit
used, which stays valid well outside the theatre's real built extent" but does not say the
corollary this review found: that *in-extent*, this direction is already correct with or without
the table entry, so the real risk this test guards against is narrower than "a pilot could hit
this." Worth one added sentence, here or in `[[BL-B156]]`'s own file, so a future reader doesn't
read a green `cross_band_case_north_to_south` test as proof the in-map scenario was ever at risk.
Not blocking — the surrounding prose is already honest about the off-map target, just not about
this specific implication.

**Checks run directly** (this worktree, not trusted from the report): `ruff format --check`
clean on everything the diff touched (the two pre-existing, unrelated `research/*.md` reformats
round 2 already disclosed are still the only findings, confirmed unrelated to this diff);
`ruff check` — all checks passed; `cd body-layer && .venv/bin/mypy src` — clean, 103 source files;
`.claude/scripts/fast-tests.sh body-layer` — 3400 passed / 4 xfailed, plus one unrelated flaky
failure (`test_mission_reading_client.py::test_request_full_polls_until_done_and_deposits_each_state`,
a timing-sensitive poll-state test untouched by either fix round) that passes cleanly in
isolation — not a regression from this branch; `tools/check_rules.py` — `ok: 4 rule file(s)
checked` (audio-adapter's own wording check still skipped, no venv in this worktree, matching
every prior round — audio-adapter has no source change in this diff range, confirmed by `git diff
--stat` against `audio-adapter/`). Count differs slightly from implementation.md's stated 3401
(this run shows 3400 plus the one unrelated flaky failure, which passes alone) — not a discrepancy
in this branch's own tests, all of which pass.

### Fix-round 2–3 verdict
APPROVED. Round 2's Syria tests and round 3's `[[BL-B156]]` guards/tests and Afghanistan
south-to-north rework are all correct, verified by mutation, and properly scoped. The
north-to-south Afghanistan (and, by the same shape, Syria) fixture does not prove what a
same-named south-to-north fixture proves — it pins the mutation via a target outside the real map,
not a reachable pilot scenario — but this is disclosed, not hidden, does not misrepresent
production behaviour, and is not worth another review cycle to word more precisely. Logged as an
optional refinement for whoever next touches this file or `[[BL-B156]]`.
