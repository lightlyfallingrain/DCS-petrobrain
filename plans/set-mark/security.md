## Security Deep Analysis: BL-19 Set Mark

Batch: Stages 1–6 + fix rounds, `f0ef35e7..1a754ccc` (`feature/bl19-set-mark`).

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

### Dependency Status

No dependency change. `lupa` (the one direct audio-adapter/body-layer dependency affected by any
Lua-rule work) is unchanged by this feature; no new package anywhere in the diff.

### Scope note

Per standing direction: a LAN peer sending Petrobrain a well-formed command is not a threat in
this project and is out of scope. This review covers arbitrary-code-execution surfaces, crash/DoS
on malformed or adversarial input, ReDoS, file/path access, and prompt-injection-shaped surfaces —
none of which this feature newly introduces beyond what is analysed below.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `audio-adapter/src/vocabulary.py:938` | New decimal-point regex (`r"(?<!\d\.)(\d+)\.(\d+)(?!\.\d)"`) | Fixed-width lookaround, no nested/overlapping quantifiers — linear time, no catastrophic-backtracking shape. Confirmed by reading the pattern structure; no adversarial-input class applies. | None |
| `audio-adapter/src/rule_patterns.py` (whole module, new `_consume_distance`/`_consume_snail_digits`/`_consume_heading`) | New numeral-slot parsers | Zero `re` usage — pure word-by-word scanning, each bounded by an explicit digit-count check (`distance` 1-6 digits + `MARK_MAX_DISTANCE_M = 1_000_000` ceiling; `snail_digits` capped at 4; `heading` takes exactly its own first 3 digit characters, splicing any excess back into the token stream rather than growing unboundedly). `match_pattern_with_ratio` copies `words` (`local_words = list(words)`) before matching, so `_consume_heading`'s in-place splice on its own `words` argument never corrupts a shared list across pattern attempts — checked directly, not assumed. | None |
| `body-layer/src/rules/actions.py` — new `MARK_ACTIONS` (`here`/`target`/`target_referent`/`exists`/`from_mark`/`from_waypoint`/`snail`) | New Lua-callable action namespace (`ACTION_NAMESPACES["mark"]`) | Every action routes through `rules.engine._make_action_wrapper`, the same validated wrapper every other action namespace uses — `isinstance` type check, `math.isfinite` guard on the float branch, and `lo`/`hi` range check before `action.invoke` ever runs (confirmed current, not assumed stale: the NaN/Inf-at-Lua-boundary gap this project hit twice before, `project_nan_infinity_int_conversion_at_lua_action_boundary`, is fixed at this call site today). No new `dostring_in`/`eval`/shell-out anywhere in the diff — `marks.lua` only calls `mark.*`/`say`/`unable`, the existing sandboxed-action idiom. | None |
| `body-layer/src/mission_memory/mark_geometry.py:92-110` (`offset_from_mark`) | `distance_m`'s stated `ActionParam` ceiling (100,000,000 m) is far wider than the voice grammar's real ceiling (`MARK_MAX_DISTANCE_M = 1,000,000`); `wgs84_to_utm`/`utm_to_wgs84` calls are unguarded for output range, and the origin's `wgs84_to_mgrs` call is unguarded for `ValueError` | **Checked empirically against a real `pyproj` install** (not assumed): swept every bearing at both the grammar's real ceiling and the action's full stated ceiling, across a representative point in every shipped theatre. Nothing raises. At the extreme end, `utm_to_wgs84` silently returns `(inf, inf)` and `wgs84_to_dcs` passes that straight through; the function is still correct because `point_in_built_region`'s two `<=` bound comparisons are both `False` for NaN and for Inf (IEEE 754), so the result is correctly rejected as off-map. This is real but fragile — it works because of an unrelated comparison's shape, not a stated invariant, and there is no test pinning the NaN/Inf case specifically. Filed `[[BL-B156]]`, not blocking. | Filed, not blocking |
| `body-layer/src/mission_memory/marks.py`, `entries.py` | New mark kinds (`offset`/`snail`), append-only `Entry` writes | Unchanged construction discipline — `Entry` is still only ever built in `store.py` (grep-enforced); no new untrusted string reaches a path, SQL, or format-string sink. Mark count grows per voice utterance, same accepted bounded-growth shape as every other per-sortie append-only structure in this codebase (`project_body_layer_bounded_growth_accepted_pattern`) — not attacker-controlled, bounded by sortie length. | None |
| `config/rules/marks.lua` | New rule file, no `dostring_in`, no numeric splice into a Lua code string | Not the `net.dostring_in`/`%d`-splice class at all (`project_dostring_in_numeric_splice_naN_clamp_gap` does not apply here) — this is the existing sandboxed rule-engine idiom (`when.speech(...)` + `mark.*` action calls), same trust boundary as every other `config/rules/*.lua` file already reviewed. | None |
| `audio-adapter/src/server.py`, `transcript_queue.py` | 9/13 lines changed | No new endpoint, no new listener. Read the diff: additive fields on the existing transcript row, nothing that widens what `/transcribe`/`/transcripts/poll` accept or exposes. | None |

### Prompt injection

No LLM-facing surface in this diff. Mark data is plain floats/strings written to mission memory
and spoken back through fixed templates (`say("mark " .. digits(r.index) .. ".")`), never
summarized or interpreted by a model. `s.descriptor` (the "mark it"/"mark that" referent string)
flows only into `console.mark_referent_target_id`, an existing deterministic resolver, not into
any brain-layer prompt.

### Verdict

**APPROVED**

### Required Fixes (if any)

None. One low-risk, non-blocking finding filed as `[[BL-B156]]` (body-layer backlog) — see table
above.
