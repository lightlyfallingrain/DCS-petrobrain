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
   second loader.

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
