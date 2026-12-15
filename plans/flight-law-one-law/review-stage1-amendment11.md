# Review — BL-B154 amendment 11 (D11-1: link-lost hand-back)

Branch `feature/bl-b154-one-law`, commit `70a481b1` (reviewed as `70a481b1~1..70a481b1`).
Video game add-on context: the simulated Mi-24P in DCS World; nothing here controls real hardware.

### Review Summary

D11-1 adds one check to `run_flight_control`'s `fc_mode == "active"` branch: no `flight_lease`
for `fc_limits.link_lost_handback_s` (default 5.0 s, bounds 2–30 s) hands the take back with
reason `link_lost`, for either law. The change is small (14 added lines in `flight_control.lua`,
purely additive — no comment or line removed), well-targeted, and the six new tests
(`test_flight_control_link_lost_lua.py`) are genuinely discriminating: I disabled the check
(`if false then`) and reproduced the claimed 5-fail/1-pass counterfactual exactly, then restored
the file and confirmed the checksum was unchanged. Full checks pass (`ruff format`/`check`,
`mypy --strict`, `luac5.1 -p` on every deployed Lua file, `fast-tests.sh aircraft-layer`: 2176
passed/16 xfailed, `--full`: 2468 passed/17 xfailed — both exactly matching the implementation
log's own numbers).

I traced each of the four things the dispatch asked me to look at:

1. **Lease arrival during a real take.** `body.py`'s `_apply_flight_requests` sends
   `flight_lease` unconditionally every poll it runs (gated only on `runner.command_reset_
   confirmed`, not on flight mode), and `handle_flight_lease_command` refreshes `fc_arm_last_t`
   on every lease received, regardless of `fc_mode`. The debug-API path (`debug_api.lua`'s
   `debug_pulse`/`debug_hold`) writes on top of the law only "while Petrovich has the controls in
   mode 1" — it does not bypass the ordinary take/lease machinery, so a debug flight (driven
   through the same voice "take" path body.py always runs) gets exactly the same lease cadence a
   live voice take does. No spurious hand-back risk there.
2. **The test harness change.** The `_run` wrapper's new bare-lease injection
   (`aircraft-layer/tests/test_flight_control_lua.py`) fires only while `mode_info().mode ==
   'active'` as read *before* that frame's real call — so it never touches the arm/unpark lease
   tests (which test the "taking"/"armed" transitions with their own leases), and never writes
   `fc_limits` (the injected lease carries no `limits`/`terrain`). It models "a connected
   body-layer" for the 97 tests whose scenarios predate this amendment and never meant to exercise
   link freshness. This is a legitimate scope boundary, not a hidden pass-through — verified by
   disabling the production check and watching the harness-modified test file still produce the
   claimed counterfactual on the *new* tests only.
3. **`link_lost` kept out of `derive_cause`.** Confirmed in `flight_desired.lua`: `HANDBACK_
   REASONS` only lists the four attitude causes; anything else at `fd_mode == "off"` falls through
   to `"release"`, which body-layer's `_SILENT_OFF_CAUSES` keeps silent. The plan's own reasoning
   (a "You have controls!" spoken only once the link returns would be stale, seconds after the
   fact) holds, and nothing in `U71`/`U73`'s four-attitude-hand-back contract is diluted — the
   whitelist is unchanged.
4. **Bounds rejection (`AC-B14`).** `apply_limits_bounds_checked` rejects the *whole* lease
   message on any one out-of-bounds key, never a partial apply, and the new tests
   (`test_an_out_of_bounds_value_rejects_the_whole_lease`) exercise exactly that: a 1.0 s or 31.0 s
   value in `limits` leaves both the old value and the old clock untouched. Confirmed by reading
   the test and by the passing run.

### Required Fixes

- **The stated reason "a paused mission does not age the lease" is backwards — it contradicts a
  measured finding already on record in this same codebase, and should be corrected (plan.md
  1.21, the code comment at `flight_control.lua`'s D11-1 check, and `aircraft-layer/CLAUDE.md`'s
  new Amendment 11 line all repeat it).** `plans/aircraft-layer/implementation.md:272` records,
  confirmed live: *"DCS's model clock (`LoGetModelTime()`) keeps advancing during a pause (~44s of
  model time elapsed while paused) — Export.lua keeps exporting throughout."* Model time does
  **not** freeze on pause; it is `t` and `fc_arm_last_t` that happen to move together, because
  `poll_command_socket` (which delivers an inbound `flight_lease`) also keeps running every frame
  during a pause, same as the export loop. The actual reason an ordinary pause does not trip D11-1
  is that both sides of the subtraction keep advancing from the same live link, not that either
  one stops. The conclusion (pause is safe) is right; the stated mechanism is wrong, and is wrong
  in a way a future reader could build on — e.g. assuming elsewhere that a paused mission freezes
  `t` for some other check. This is exactly the "X, so Y" pattern this role's own memory flags:
  correct conclusion, unsupported (here, contradicted) reason. Fix: rewrite the three occurrences
  to say the lease keeps arriving (and `t` keeps advancing) together during a pause, rather than
  that a pause stops time. No code or test change is needed — this is a reasoning/comment fix
  only, and I could not construct a live scenario where the wrong mechanism actually produces a
  wrong hand-back (mission restart and `reset(epoch)` both route through `on_stop`, which drops
  `fc_mode` to `"off"` and clears `fc_arm_last_t` before the active-mode branch is ever reached
  again, so neither of those model-time jumps is affected by this error either).

### Optional Refinements

- No test exercises the pause case directly (a model-time value that jumps forward while
  `fc_arm_last_t` is held fixed, simulating a stalled poll loop during a pause). Given the
  Required Fix above shows the real safety property rests on the lease channel staying live, not
  on time freezing, a test pinning "if the lease stops arriving during what DCS calls a pause, the
  5 s rule still fires" would make that property explicit rather than implicit. Not blocking: the
  mechanism is the same `t - fc_arm_last_t` comparison the existing tests already cover
  exhaustively at the ordinary (unpaused) boundary, and a stalled poll loop during pause is not
  distinguishable, from this module's point of view, from a stalled poll loop at any other time.
- `link_lost_handback_s` is not sent by body-layer and has no `tuning.real` entry, so it is only
  changeable at the Lua default today. The implementation log already discloses this
  ("Behaviour-affecting: if the user wants it tunable from `tuning.toml`, that is the step") — I
  agree with leaving it as the minimal change; flagging only so it is not lost before a future
  pass touches this value.

### Verdict

APPROVED WITH MINOR FIXES

### Review Confidence

Full read. Read the plan section (1.21), the Part 1 pilot note, the implementation summary, and
the alignment check; read every changed line of the diff; ran the full subproject check suite
(`ruff format --check`, `ruff check`, `mypy --strict`, `luac5.1 -p` on every deployed `.lua` file,
`fast-tests.sh aircraft-layer` and `--full`) and reproduced the counterfactual by hand
(disabling the check, confirming the claimed 5 failures/1 pass, restoring the file, confirming the
checksum was unchanged). Traced lease delivery through `body.py`'s poll loop and `debug_api.lua`'s
own scope note to confirm neither a voice take nor a debug-flight take can be handed back
spuriously by this rule.
