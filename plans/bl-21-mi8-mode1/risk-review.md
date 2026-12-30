# BL-21 Mi-8 Mode 1 -- Performance & Security review

Role: Performance & Security. Revision: HEAD `49a1931ab` (parent `d5b586012`), verified against the
worktree. DCS World video game add-on; no real hardware.

## Verdict: APPROVED

Performance: APPROVED. Security: APPROVED.

## Scope

`speed_row` (`flight_law_one.lua:1601-1627`) gets a `gaining` branch using the profile's own
`one_law.hover_out_accel_mps2` (Mi-8MT only, `flight_profile.lua:1234`, value 2.2); `debug_api.lua`
adds it to `ONE_LAW_KEYS` (line 369, bounds 0.8-3.0).

## Evidence

- **Per-frame cost**: isolated microbench of old vs. new `speed_row`, 2,000,000 calls each,
  `lua5.1` (`/tmp/claude-1000/s/159250896042/scratchpad/perf/bench_speed_row.lua`): 279.9 ns/call
  old, 329.5 ns/call new, +49.5 ns/call. Against a DCS export tick (tens of ms), this is immaterial
  (<0.0003%). No new table/closure allocation: both branches already returned one literal table,
  same as the parent.
- **Lua 5.1 limits**: new locals (`out`, `g_out`) stay well inside the function; no new upvalues or
  nested closures. Checked by inspection of `flight_law_one.lua:1601-1627`.
- **Non-finite/out-of-range inputs**: `lam` is always `clamp(.., 0.0, 1.0)` from `M.lambda_of`
  (line 156) or defaults to 1.0; `g_s` is always `schedule()`'s finite, bounded output (line
  652-658). `out` (`cfg.hover_out_accel_mps2`) is guarded by `finite(out)` (definition at line 64),
  so a profile without the field (`nil`) or a non-number safely falls through to the unchanged
  branch -- confirmed directly against the Mi-24P profile (below). The `gaining` flag
  (`speed_goal > nx.ref_spd.x`, line 2347) is a plain comparison: NaN on either side yields `false`,
  not an error. Resulting `v_hi`/`a_max`/`j_max` stay bounded by `max(v_max, out)`-type expressions
  with `out` itself clamped 0.8-3.0 by `debug_api.lua` -- no path to an implausible stick value.
- **Debug-setting lifecycle**: ran `handle_profile_command` directly against the real
  `flight_profile.lua` profiles
  (`/tmp/claude-1000/s/159250896042/scratchpad/perf/check_mi24p_refusal.lua`). Mi-24P:
  `one_law__hover_out_accel_mps2` refused ("is not a number setting of the active profile" -- the
  field is simply absent there). Mi-8MT: 2.9 accepted, 3.1 and 0.5 refused ("must be from 0.8 to
  3"), `{"reset":true}` restored 2.2, and a fresh set followed by `M.on_stop()` (mission stop) also
  restored 2.2. All through the existing, unmodified `profile_saved`/`restore_profile` mechanism --
  no new restore path was added.
- **Tests**: `pytest tests/test_mi8_bench_lua.py tests/test_debug_api_lua.py` -- 74 passed,
  including the generic all-keys bounds/reset test (now 44 keys) and the new
  `test_start_out_of_the_hover_puts_the_nose_about_10_deg_down`,
  `test_the_faster_start_fades_out_with_speed`, `test_slowing_down_is_untouched_by_the_faster_
  start` cases, which exercise `hover_out_accel_mps2 = nil` on the Mi-8 profile directly.
- **Network/trust exposure**: `debug_profile` is the existing collector-reached, flag-gated
  mechanism (`debug_api.lua:1-60`, transport unmodified); this diff only adds one table entry and
  a comment. No widening of exposure.
- **Secrets/personal data/device names/local addresses**: reviewed the full diff (Lua, both test
  files, `BL-B188.md`, backlog, acceptance doc, `implementation.md`) -- none found. The verbatim
  user quote in `BL-B188.md` is flight feedback, not personal data.

## Findings

None at any severity.

## Verification limits

Did not re-verify the collector/network transport itself (unchanged by this diff, out of scope).
Did not measure on the real DCS export tick (no running mission available here); the isolated
Lua 5.1 microbench is used as the load-bearing timing evidence instead.
