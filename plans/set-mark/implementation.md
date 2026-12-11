### Implementation Summary

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

All six stages built on `feature/bl19-set-mark`, one commit per stage (plus one commit removing
two accidentally-committed `.venv` symlinks from a broad `git add`). Followed the plan as written
except three places, each flagged below with the exact departure and why.

### Files Changed

**Stage 1 (audio-adapter)**
- `audio-adapter/src/rule_patterns.py` — `distance` slot (`_consume_distance`, digit-by-digit
  concatenation, "point" for a decimal, required km/m unit word, `MARK_MAX_DISTANCE_M` ceiling)
  and `snail_digits` slot (`_consume_snail_digits`, 1-4 digits 1-9, dash-joined).
  `MARK_MAX_DISTANCE_M` declared as an ordinary module constant, not a `tuning.*` declaration —
  that loader only exists in body-layer today.
- `body-layer/config/rules/README.md` — documented both new slot types in the "Slot types" table.

**Stage 2 (body-layer actions)**
- `body-layer/src/rules/actions.py` — `MarkActionOps`, `ActionContext.mark_ops`, `MARK_ACTIONS`
  (`here`/`target`/`exists`/`from_mark`/`from_waypoint`/`snail`), `"mark"` in `ACTION_NAMESPACES`.
- `body-layer/src/belief/speech.py` — `OFF_MAP`/`NOT_ON_MAP`/`NO_WAYPOINTS`/`NO_SUCH_CONTACT`
  unable reasons.

**Stage 3 (PTT-release ownship capture)**
- `body-layer/src/body.py` — `ConsolePerceptionRunner.ownship_history` (ring buffer),
  `OWNSHIP_HISTORY_DEPTH` tunable, `ownship_at_or_before`.
- `body-layer/src/belief/crew_console.py` — `CrewConsole.ptt_release_wall` field, threaded through
  `handle_command`/`handle_transcript`/`_act_on_voice_decision`.
- `audio-adapter/src/transcript_queue.py`, `audio-adapter/src/server.py` — `TranscriptEvent.
  t_ptt_release_wall`, carried from the already-parsed `/transcribe` body field onto
  `GET /transcripts/poll` (R1's finding: it reached `/transcribe` but never reached the poll row).
- `body-layer/src/body.py` — `_poll_transcripts`'s "close enough" fallback chain
  (`t_ptt_release_wall` → `t_wall` → `None`/live sample), per U28.
- `body-layer/config/defaults.toml` — regenerated for `OWNSHIP_HISTORY_DEPTH`.

**Stage 4 (mark geometry and the write path)**
- `body-layer/src/mission_memory/marks.py` — every mark kind now writes `y=None` (D1); `mark_here`
  takes `(x, z)` resolved by the caller rather than an `OwnshipState`; new `mark_offset`/
  `mark_snail` sharing `_write_mark`/`_mark_position`.
- `body-layer/src/mission_memory/entries.py` — `MarkAnchor` widened with `"offset"`/`"snail"`.
- `body-layer/src/mission_memory/mark_geometry.py` (new) — `offset_from_mark` (D4),
  `resolve_snail` (D7 REVISED), `point_in_built_region`.
- `body-layer/src/mission_memory/tools.py` — `remember_location`'s `mark_here` call site updated
  for the new `(x, z)` signature.
- `body-layer/src/body.py` — `_mark_here_fn`/`_mark_target_fn` patched to the new `mark_here`
  signature (torn out properly in Stage 5).

**Stage 5 (Lua rules, legacy-path removal)**
- `body-layer/config/rules/marks.lua` (new) — `mark_here`, `mark_target`, `set_mark_from`,
  `set_mark_snail`.
- `body-layer/src/body.py` — removed `_mark_here_fn`/`_mark_target_fn`; added `_mark_ops_fn`
  (six closures), `_PHONETIC_ALPHABET`, `_mark_now_sim`; wired onto `rule_runtime.ctx.mark_ops`
  once `mission_memory`/`crew_console` exist (the same late-binding `_run_crew_text_poll_loop`
  already used for the old closures).
- `body-layer/src/belief/crew_console.py` — removed `mark_here_fn`/`mark_target_fn` fields,
  `_handle_mark_here`/`_handle_mark_target`, their `handle_command` elif branches, and their
  `DISPATCHED_COMMAND_TOKENS` entries (mirroring `turn_heading_relative`'s own precedent); added
  `mark_target_contact_id`/`mark_referent_target_id`.
- `body-layer/src/rules/actions.py` — added `MarkActionOps.target_referent` and the
  `mark.target_referent(descriptor, clock)` action (see Finding 1 below).
- `audio-adapter/src/vocabulary.py` — removed `mark_here`/`mark_target` from `TOKENS`/`PHRASES`.

**Stage 6 (docs + roadmap)**
- `body-layer/ROADMAP/BL-19.md` — superseded the "offset mark sits on the ground" line (struck,
  not deleted, pointing at D1); updated "What exists today" to the five-form mechanism.
- `body-layer/config/rules/README.md` — added the six `mark.*` actions to the "Actions" table.

### Departures from the plan (flagged, not silently absorbed)

1. **"mark it"/"mark that" (`[[BL-B102]]`'s referent form) was dropped entirely by the plan's own
   illustrative Lua snippet.** `mark.target()` always resolves "the currently selected attack-run
   target," never the mentioned contact — but U26's own answer says the referent case is "covered
   separately," implying it should keep resolving differently. Fixed: added
   `mark.target_referent(descriptor, clock)` (wrapping a new `CrewConsole.
   mark_referent_target_id`, itself wrapping the existing `_resolve_referent_target`), and the
   `mark_target` Lua rule now branches on `s.referent` — `audio-adapter`'s
   `command_matcher._parse_mark_slots` injects that slot onto this same token independently of
   whether the rule's own literal pattern matches "it"/"that" (it never does).
2. **The plan's own `set_mark_from` pattern (`<bearing_deg:heading>, <distance:distance>`) can
   never match a real transcript.** `vocabulary.normalize_for_match` strips every `.`/`,` before
   any pattern sees the words (confirmed by running `match_pattern` directly, not assumed), so the
   literal `,` is unmatchable; worse, with no separator at all the two adjacent pure-digit slots
   (`heading`'s exact-3-digit grammar, `distance`'s digit-by-digit grammar) bleed into one 5+-digit
   run and `heading` fails outright. Replaced the comma with the literal word `distance`:
   `"... <bearing_deg:heading> distance <distance:distance>"`.
3. **`MARK_MAX_DISTANCE_M` is an ordinary module constant in `audio-adapter`, not a `tuning.*`
   declaration.** That loader exists only in body-layer; per root `CLAUDE.md`'s own instruction,
   flagged here as wanting the mechanism if audio-adapter ever grows one, rather than inventing a
   second loader. The value itself (1,000,000 m) is the accepted-value item (U27), not a
   self-invented ceiling.

### Known gaps, surfaced rather than built around

- **A literal "." decimal marker in `distance` is unreachable.** "3.5" transcribed verbatim
  normalizes to "35" before any slot sees it (same stripping as above), indistinguishable from
  digit-by-digit "3 5" (which concatenates to 35 under this slot's own rule). Only the spoken word
  "point" reliably reaches a decimal. Pinned by
  `TestDistanceSlot::test_a_literal_decimal_point_is_a_known_limitation`.
- **`mark_here`/`mark_target`'s readback is no longer deferred through `CrewConsole.
  _speak_or_defer` while `CalloutScheduler.busy_until_sim` is modeled busy.**
  `body-layer/CLAUDE.md`'s "Every positional readback is deferred..." paragraph names
  `mark_target` by name, alongside `select_target`/`step`/`follow`/`watch_nearest`/the `report`
  family — all still on the old path. The Lua-rule dispatch branch in `handle_command` has no
  generic equivalent; only `flight_control*` categories get one, through a different mechanism
  (`pending_flight_readback_lines`). Building a generic fix for every `"always"`-category rule is
  a materially bigger change than this plan asked for. Pinned by
  `test_mark_rule_dispatch_is_not_deferred_by_the_busy_channel` so a future fix is a deliberate
  decision, not an accidental revert.
- **R3 (Kola duplicate-zone ambiguity)** and **R2 (26-word phonetic word-set collision-check
  cost)** — both accepted/measured in the plan. R2 measured clean: `tools/check_rules.py
  --adapter-python` (the real collision check, including the 26-word word-set) completed with no
  timeout and zero failures.

### Tests Added

- `audio-adapter/tests/test_rule_patterns.py` — `TestDistanceSlot` (12 tests: digit-by-digit vs.
  "point" decimal, every unit spelling, disallowed units, the ceiling, the "." limitation),
  `TestSnailDigitsSlot` (6 tests: depth 1-4, a 5th digit, a 0 digit, a missing dash).
- `body-layer/tests/test_rules_mark_action.py` (new) — every `MARK_ACTIONS` wrapper through the
  real Lua sandbox (`mark.here`, `mark.target`'s `NO_SUCH_CONTACT`, `mark.target_referent`'s
  `NO_REFERENT`, `mark.exists`'s dynamic "unable, no mark N", `mark.from_mark`'s `OFF_MAP` and a
  bound violation, `mark.snail`'s `NOT_ON_MAP`, `mark.from_waypoint`'s fixed stub, and
  `mark_ops=None`'s `NOT_READY` degrade).
- `body-layer/tests/test_set_mark_ownship_history.py` (new) — `ownship_history`'s per-poll append
  and bound, `ownship_at_or_before` (empty/exact/nearest-at-or-before/fallback-to-oldest).
- `body-layer/tests/test_mission_memory_marks.py` (rewritten) — every mark kind's `y=None`,
  `mark_offset`/`mark_snail`'s own anchors.
- `body-layer/tests/test_mission_memory_mark_geometry.py` (new) — `point_in_built_region`,
  `offset_from_mark` control points (independently recomputed via `dcs_coords`'s own lower-level
  primitives, not by re-running the function under test), an off-map case, `resolve_snail`'s own
  round trip, the real Caucasus cross-zone case, a synthetic Kola duplicate-zone case, `NOT_ON_MAP`.
- `body-layer/tests/test_mark_fn_theatre.py` (rewritten) — `_mark_ops_fn`'s `here`/`target`
  closures reading `runner.theatre` live across a switch.
- `audio-adapter/tests/test_command_matcher_rules.py` — `TestMarkRules` (all four rule ids matched
  through the real grammar).
- `audio-adapter/tests/test_command_matcher.py` — `TestMarkHereMarkTarget` rewritten (no-rules
  baseline only); `TestReferentSlots`'s two mark tests updated to pass a stand-in compiled rule.
- `audio-adapter/tests/test_transcribe_api.py` — `t_ptt_release_wall` reaching the poll row.
- `body-layer/tests/test_crew_console_mission_memory.py` (rewritten) — rule-dispatch through a
  faked `rule_runner`, plus the busy-channel non-deferral pin (Known gap, above).
- `body-layer/tests/test_crew_console.py` — the referent-mark test and the brain-command
  differential test updated for rule-dispatch; `TestBrainCommandsAreRealDispatchTokens` widened to
  accept a real shipped Lua rule id alongside the static `DISPATCHED_COMMAND_TOKENS` set.
- `body-layer/tests/test_rules_flight_actions.py` — the shipped-rule-set id list extended with the
  four new ids.
- `body-layer/tests/test_mission_start_reset.py` — the `CrewConsole` preserve-set enumeration no
  longer names the two removed fields.

### Comments pruned

None beyond the ordinary docstring updates listed above — no `#:` tuning declaration's own
semantics changed, and no stale "what changed"/boundary-case prose was found attached to code this
pass touched (the removed `_handle_mark_here`/`_handle_mark_target` bodies took their own
docstrings with them).

### Checks

**audio-adapter/**
- `ruff format --check`: pass
- `ruff check`: pass
- `mypy src`: pass (no issues, 17 source files)
- `pytest -q`: 615 passed, 2 skipped

**body-layer/**
- `ruff format --check`: pass (254 files)
- `ruff check`: pass
- `mypy src`: pass (no issues, 103 source files)
- `pytest -q` (full suite, `-n auto`): 4087 passed, 4 xfailed
- `tools/check_rules.py --adapter-python <audio-adapter venv>`: `ok: 4 rule file(s) checked`
  (includes the real `PUT /rules`-equivalent collision check over the 26-word phonetic word-set —
  no timeout, zero failures, R2's own risk measured clean)

**dcs-coords/** — not touched this plan (no changes to `src/dcs_coords/`).

**Command map**: `python3 .claude/scripts/command-map-check.py` reports STALE — `mark_here`/
`mark_target`/`set_mark_from`/`set_mark_snail` are not on the map yet, and the map's own
`mark_here`/`mark_target` entries are stale (no longer in `TOKENS` or matching the real rules).
Per the implementer brief, the map itself was not redrawn — that is `/command-map`'s job.

### Fix round, 2026-12-11 (Amendment 2 above)

Two fixes, both already laid out verbatim in `plan.md`'s Amendment 2 — see that section for the
user's own direction and the reasoning; this entry is the file/test inventory.

**Files Changed**

- `audio-adapter/src/vocabulary.py` — `normalize_for_match` now rewrites a genuine
  `digits.digits` run (one dot, not chained to another on either side — `(?<!\d\.)(\d+)\.(\d+)
  (?!\.\d)`) to the word "point" before the general punctuation strip. The pre-existing
  bearing-digit explosion (after the literal word "bearing") is unchanged and deliberately **not**
  widened to "heading" — tried and reverted, see below.
- `audio-adapter/src/rule_patterns.py` — `_consume_heading` rewritten: gathers its own contiguous
  digit run (digit words, raw numerals of any length, homophones), reads the first three
  characters as the value, and splices any leftover characters of an over-long word back into the
  match's own word list as single-character tokens for whatever comes next.
  `_consume_distance`'s docstring updated (the "." gap it used to name is closed by the caller's
  own normalization, not by this function). `match_pattern_with_ratio` now matches against a
  private `list(words)` copy rather than the caller's own list — required once a slot's own
  `consume` could mutate the word list mid-match, since both `match_rule_with_ratio` and
  `command_matcher._match_rules` call it repeatedly against one shared list.
- `body-layer/config/rules/marks.lua` — `set_mark_from` is now two patterns (list form, `[[BL-17]]`
  multi-pattern): the existing literal-"distance"-keyword form, plus a new one with the bearing and
  distance slots directly adjacent.
- `body-layer/config/rules/README.md` — `heading`'s and `distance`'s own table rows updated for
  the new truncation/splice behaviour and the now-reachable literal "." decimal.

**Tests Added**

- `audio-adapter/tests/test_rule_patterns.py` — `TestHeadingSlotTruncatesBeforeAnAdjacentDigitSlot`
  (digit-by-digit, two merged words, one fully-merged word needing the mid-word splice, a decimal
  distance right after, the "heading" anchor word, a short run that still fails); `TestDistanceSlot`
  `test_a_literal_decimal_point_is_now_recognised` (replaces the former known-limitation test) and
  `test_a_dotted_bearing_chain_is_not_mistaken_for_a_decimal` (the "1.8.0" regression guard).
- `audio-adapter/tests/test_command_matcher_rules.py` — `_SET_MARK_FROM_RULE` widened to the
  two-pattern shape; `test_set_mark_from_bearing_then_distance_with_no_separator` (parametrized over
  the three no-decimal digit-grouping forms), `test_set_mark_from_bearing_then_decimal_distance_
  with_no_separator`, `test_set_mark_from_heading_anchor_also_truncates_to_three_digits` — all
  through the real `match_transcript` path, not just `parse_pattern`/`match_pattern` directly.

**Checks**

- audio-adapter: `ruff format --check` pass (37 files), `ruff check` pass, `mypy src` pass (17
  source files), full `pytest -q` 628 passed / 2 skipped, `fast-tests.sh audio-adapter` 566 passed
  / 2 skipped.
- body-layer: `ruff format --check` pass (254 files), `ruff check` pass, `mypy src` pass (103
  source files), `fast-tests.sh body-layer` 3386 passed / 4 xfailed; `tools/check_rules.py`
  standalone and `--adapter-python ../audio-adapter/.venv/bin/python` both `ok: 4 rule file(s)
  checked`.

**Notable discovery**: the first attempt at Fix 2 (widening `normalize_for_match`'s bearing
explosion to also fire after "heading") passed every test the plan or the prior implementation
pass had named, and still broke a real, pre-existing test
(`test_flight_rules_matching.py::TestTurnHeadingAbsolute::test_heading_alone_without_the_verb_does_not_match`)
in a file this fix round never touched otherwise — found only by running the *full* audio-adapter
suite before declaring done, not the targeted/fast selection. Flagging per this role's own standing
instruction on scoping verification to the containing mechanism rather than the edited line: a
shared normalization function has call sites well outside the one grammar being fixed.

### Review-fix round (`plans/set-mark/review.md`, 2026-12-11)

Three Required Fixes, all applied as stated.

1. **`resolve_snail`'s band-crossing gap (the genuine correctness bug).** The old code derived a
   single MGRS band from ownship's own current position and tried every zone at that one band —
   wrong on the stated premise ("these theatres each span well under one 8-degree MGRS band"),
   which the reviewer disproved for Afghanistan by direct computation. Re-ran that same computation
   (`dcs_coords.mgrs.wgs84_to_mgrs` against each theatre's own published WGS84 bound) before
   touching the code, independently of the reviewer's own numbers, and it **also shows Syria
   crossing the same R/S boundary at 32°N** (lat 31.194762–37.999037) — not flagged in
   `review.md`, which only checked Caucasus/Kola explicitly and inferred Afghanistan was the one
   exception. Fixed both: added `_THEATRE_MGRS_BANDS` (Syria/Afghanistan: `("R", "S")`; Caucasus:
   `("T",)`; Kola: `("W",)`), and `resolve_snail` now tries the union of ownship's own dynamically
   computed band **and** every band that table names for the theatre — not a replacement of the
   dynamic computation, because dropping it outright (my first attempt) broke the existing
   `test_resolve_snail_kola_duplicate_zone_case_nearest_ownship_wins` control fixture, whose
   synthetic ownship position sits at a real band ("T") the theatre's own geography never actually
   reaches; the test's own control values only make sense if `resolve_snail` still tries whatever
   band ownship's position itself resolves to, in addition to the theatre's real band(s). Added
   `test_resolve_snail_afghanistan_cross_band_case_south_to_north`/`_north_to_south` (both
   directions across the boundary); the existing Caucasus cross-zone and Kola nearest-ownship tests
   stayed green, confirmed by running the full file, not just the new tests.
2. **`body-layer/CLAUDE.md`'s stale `mark_target` deferral claim.** Struck `mark_target` from the
   "Every positional readback is deferred..." paragraph's list (the `~~strikethrough~~` +
   "Superseded `<date>`" form `docs/PROCESS.md`'s "Superseding a decision" convention and
   `BL-19.md`'s own Stage 5 fix already used, not a silent delete) and added the pointer: it now
   dispatches through the Lua-rule engine, which has no `_speak_or_defer` equivalent, and is spoken
   in queue order instead — accepted by the main loop, kept from overlapping by `SpeechWorker`'s own
   FIFO rather than this mechanism.
3. **U27 ledger gap.** Added "(U27)" to the `MARK_MAX_DISTANCE_M` departure sentence (§3 above).
   `.claude/scripts/accepted-items-ledger.sh plans/set-mark` now reports U26/U27/U28, all three.

**Checks (this round).** `ruff format` reformatted one file (the two new test functions' line
length), `ruff check`/`mypy src` clean (103 source files), `fast-tests.sh body-layer` 3394
passed / 4 xfailed, `tools/check_rules.py` `ok: 4 rule file(s) checked`. audio-adapter untouched
this round — no re-run needed.

### Review-fix round 2 (`plans/set-mark/review.md`'s fix-round review, 2026-12-11): Syria
cross-band test gap

One required fix: `test_mission_memory_mark_geometry.py` had no cross-band test for Syria — only
Afghanistan got one, from the first review — even though `_THEATRE_MGRS_BANDS` already carries
`"Syria": ("R", "S")` and Syria's own R/S crossing at 32°N was independently confirmed above.
Dropping `"Syria"` from that table would not have failed a single test.

Added `test_resolve_snail_syria_cross_band_case_south_to_north`/`_north_to_south`, built the same
way as the Afghanistan pair — independent control values via `dcs_to_snail`/`snail_to_dcs`, never
round-tripping `resolve_snail` itself — but **not with the same latitude pairing**, for a reason
worth recording rather than copying blindly:

- Afghanistan's own fixture (30°N/34°N, ~445 km apart) does not actually kill the mutation either
  — checked directly by popping `"Afghanistan"` from the table and re-running those two tests
  unchanged: both still pass. At that separation, `mgrs_to_wgs84`'s own northing-cycle-selection
  heuristic (the ±1-cycle search around the wrong band's approximate latitude,
  `dcs_coords/mgrs.py`) still lands on the correct 2,000 km cycle by luck, because ownship's own
  real band is already tried unconditionally (`resolve_snail`'s `{ownship_band} | ...` union) and
  the gap is well inside that heuristic's one-cycle tolerance. This is a real, pre-existing gap in
  the already-reviewed-and-approved Afghanistan tests, not something this round's brief asked for
  — noted here rather than fixed quietly, since widening it is a separate, user-approved decision.
- The south-to-north Syria fixture instead uses latitudes near Syria's own real extremes
  (31.3°N/37.9°N, ~733 km apart) — wide enough that the cycle heuristic picks the wrong cycle once
  the table entry is gone (confirmed directly: removing `"Syria"` makes the test's assertion fail
  with a result ~2,000 km off, not `None`), while still resolving correctly, unambiguously, with
  the entry present.
- The north-to-south direction cannot use the same close pairing for a second, different reason:
  at wide enough separation to break the cycle heuristic, the *other* disambiguation rule
  (nearest-candidate-to-ownship, the Kola mechanism) starts preferring the wrong, 2,000-km-distant
  cycle's candidate over the real one — confirmed by direct computation — so a huge,
  ownship-centred region (the pattern every other fixture in this file uses) would fail even with
  the table entry present. That test instead uses a region sized tightly around the real target
  (100 km half-extent) rather than ownship's own huge one, which excludes the wrong-cycle
  candidate by bounds instead of relying on proximity, and resolves to `None` (not a wrong value)
  once the table entry is removed.

Checked, then restored: edited `_THEATRE_MGRS_BANDS` in `mark_geometry.py` to drop `"Syria"`, ran
the two new tests (`-k syria`) and confirmed both fail — south-to-north on a wrong value,
north-to-south on `None` — then restored the file and confirmed the restored file's `shasum`
matches the pre-edit one exactly before re-running the full suite green.

**Checks (this round).** `ruff format --check`/`ruff check` clean on the touched test file (and on
`body-layer/` as a whole, aside from two pre-existing, unrelated `research/*.md` code-block
reformats this round did not touch); `cd body-layer && .venv/bin/mypy src` clean, 103 source
files; `.claude/scripts/fast-tests.sh body-layer` 3396 passed / 4 xfailed (two more passes than
the prior round's 3394, matching the two new tests). No source-code change ships this round — only
the two new tests.

### Review-fix round 3: `[[BL-B156]]` (Security change request) and the Afghanistan cross-band
test gap round 2 flagged but did not fix

**Fix A — `[[BL-B156]]`.** `mark_geometry.offset_from_mark` now checks `math.isfinite` explicitly
on the UTM-offset intermediate (`easting + d_east`/`northing + d_north`, before the
`utm_to_wgs84` call) and on `new_lat`/`new_lon` (before the `wgs84_to_dcs` call) — the backstop
no longer depends on `point_in_built_region`'s `<=` comparisons happening to reject NaN/Inf as a
side effect of an unrelated bound check. The origin's own `wgs84_to_mgrs(lat, lon)` call (the
second unguarded site the backlog item named) is now wrapped in the same `try/except ValueError`
pattern the two `dcs_to_wgs84`/`wgs84_to_dcs` calls in the same function already used.

`rules.actions.MARK_ACTIONS`'s `from_mark` action's `distance_m` `ActionParam` ceiling is lowered
from 100,000,000 m to 1,000,000 m — the voice grammar's own real, reachable ceiling
(`MARK_MAX_DISTANCE_M`, `audio-adapter/src/rule_patterns.py`, U27). **Second literal, not a
shared import**: audio-adapter and body-layer have no sanctioned in-process import between them
(root `CLAUDE.md` "Subprojects" names only the body-layer<->world-model seam and `dcs_coords`),
so `actions.py`'s own `1_000_000` is a deliberately kept-in-sync duplicate of U27's number, not a
fresh literal — the comment at the declaration says so and cites `[[BL-B156]]`/U27 as where the
two must stay matched if either ever changes.

Tests added, all in `test_mission_memory_mark_geometry.py`:
`test_point_in_built_region_rejects_nan_and_inf` (direct NaN/Inf pin on the comparison itself, the
backlog item's own suggested fix), `test_offset_from_mark_nan_distance_returns_none_not_raise`,
`test_offset_from_mark_inf_distance_returns_none_not_raise`,
`test_offset_from_mark_at_voice_ceiling_stays_finite` (confirms the real ceiling, 1,000,000 m,
still produces a normal finite result — not an edge case itself), and
`test_offset_from_mark_far_over_the_ceiling_returns_none_not_raise` (`1e300`, far past anything
the grammar or the tightened `ActionParam` can ever hand the function, confirming the new
`math.isfinite` guards — not an exception — are what reject it).

**Fix B — Afghanistan cross-band tests did not kill their own mutation.** Round 2's own review
found and recorded this gap (quoted above: *"Afghanistan's own fixture (30°N/34°N, ~445 km apart)
does not actually kill the mutation either"*) but left it unfixed, since round 2's brief was Syria
only. Reworked both Afghanistan tests the same way round 2 reworked Syria's:

- `test_resolve_snail_afghanistan_cross_band_case_south_to_north`: widened the pairing from
  30.0°N/34.0°N to 30.0°N/38.0°N (ownship still well inside Afghanistan's own real extent,
  29.7358-38.4958; target near the real northern extreme). Confirmed directly: at this
  separation, dropping `"Afghanistan"` from `_THEATRE_MGRS_BANDS` now resolves ~2,000 km off the
  real target (`mgrs_to_wgs84`'s northing-cycle heuristic picks the wrong cycle), failing the
  test's own `assert result == (expected_x, expected_z)` — the gap round 2 found, now closed for
  this direction.
- `test_resolve_snail_afghanistan_cross_band_case_north_to_south`: the reverse direction could not
  be broken by widening within Afghanistan's own real extent alone — the two real-extent
  latitudes (29.7358/38.4958) are only ~6.3 degrees from band S's own cycle-approximation
  latitude (36°N, the band's midpoint), under the heuristic's ~9-degree one-cycle tolerance in
  this direction, so the wrong cycle is never picked no matter which in-extent pair is chosen
  (confirmed by direct sweep). Followed Syria's own north-to-south precedent instead: target
  latitude (24.5°N) placed outside Afghanistan's real registered extent —
  `theatre="Afghanistan"` only selects the projection fit used, which stays valid well outside the
  theatre's real built extent, and the test's own region stands in for any real bounds check — to
  open a wide enough gap (11.5 degrees) to force the wrong cycle, with a region sized tightly
  around the real target (100 km half-extent) rather than ownship's wide 2,000 km-radius region,
  excluding the resulting far-off wrong-cycle candidate by bounds rather than relying on
  proximity. Confirmed directly: dropping the table entry now resolves to `None` instead of the
  real target.

Checked both, then restored: popped `"Afghanistan"` from `_THEATRE_MGRS_BANDS`, ran both tests
(`-k afghanistan_cross_band`) and confirmed both fail — south-to-north on a ~2,000 km-off wrong
value (`assert None == (-1050398.0, ...)` for north-to-south, a wrong-valued tuple for
south-to-north) — then restored the file and confirmed the restored file's `shasum`
(`ef1792fca8f9e5235e4e990ba7581245654bace8`) matched the pre-edit one exactly before re-running
the full suite green.

**Checks (this round).** `ruff format --check`/`ruff check` clean on `src`/`tests`; `cd body-layer
&& .venv/bin/mypy src` clean, 103 source files; `.claude/scripts/fast-tests.sh body-layer` 3401
passed / 4 xfailed (five more passes than round 2's 3396, matching the five new tests);
`tools/check_rules.py` `ok: 4 rule file(s) checked`. audio-adapter untouched this round (no source
change there) — `rule_patterns.py`'s `MARK_MAX_DISTANCE_M` is cited, not imported or edited.
