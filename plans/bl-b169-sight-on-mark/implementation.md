# BL-B169 — implementation report

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the 9K113 is a simulated sight, nothing here touches real hardware.

Implementer role performed by the main loop under `/non-agentic-workflow`, 2026-12-17, against
`plan.md` Amendments 1–3 ("Revised stages").

## Accepted decisions — accounted for

| U | answer | where |
|---|---|---|
| U1 | yes — deferred "look" waits for alignment | Stage 2: `drain_pending_point_request` waits for `sight_aligned`; `POINT_READY_TIMEOUT_S` 5 → 25 s |
| U2 | "sight like eyes, wherever commanded (within gimbal limits)" → Amendments 2–3 | Stage 1: D11 box legs, D12 commanded-area-or-nothing |
| U3 | yes — eyes and binoculars until the gyros align | Stage 1: `decide(sight_usable=…)` |

## What changed

**Stage 1 — one scan, all optics** (`58846144`)
- `belief/optic_policy.py` `decide`: new `sight_usable: bool = True`. When `False` with
  `home_phase is SIGHTING` and no ATGM sight lock, the cycle runs with `home_phase` masked to
  `SCANNING` (eyes, binoculars, the commanded scan) and `home_phase` restored on the way out, so the
  sight is re-entered through the ordinary glance-away return once usable. No new state.
- `body.py`: the three sight legs are computed before `decide_optic`; `sight_usable` = head will be
  free (OBSERV + lamp 898) **and** (no scan commanded, or a leg reaches the commanded area, or a
  bounded `look` is running). `align_observed`/`head_will_be_free` moved above the call (same
  values; the post-decide sight cap still uses them).
- `body._sight_in_regard_sweep`: a `ScanPlan.search_box` (scan mark) is the area — each leg takes
  the part of its range band inside the box, aimed at the box's ground (`box.height_m`).
- `body._sight_out_of_regard_sweep`: the out-of-gimbal remainder of a mark box goes to the
  binoculars, at the box's range and ground.
- `body._sight_commanded_sector`: a multi-leg compass scan now spans its legs instead of falling to
  the default sector (D12).
- `body._scan_is_commanded`: new helper.

**Stage 2 — deferred "look"** (`d64e5aa4`)
- `CrewConsole.sight_aligned` (refreshed per poll in `body.py` from `sight_head.mode == "free"`).
- `drain_pending_point_request` waits for `sight_ready and sight_phase_is_sighting and
  sight_aligned`; drops the request silently while an attack run is engaged.
- Pending request cleared by every `_POINT_LOOK_SUPERSEDING_TOKENS` command, by `scan_point`, and by
  the pilot's "observ off" (D5 — pre-existing gap: only the drain ever cleared it).
- `POINT_READY_TIMEOUT_S` 25 s, range 5..60; `config/defaults.toml` regenerated and read.

**Stage 3 — rule** (commit after `d64e5aa4`)
- `param.observ()` → `"off"`/`"aligning"`/`"ready"`.
- `marks.lua` `scan_mark`: "scanning mark N. Recommend observ on." when OBSERV is off, the player is
  in the pilot seat and Petrovich is not flying; otherwise "scanning mark N.".
- `config/rules/README.md`: `param.observ` row, `point.scan` row says the 9K113 joins.

## Departures from the plan (judgement, flagged)

1. **Scan-mark box vs the sight's range bands.** D11 said "the box". Each sight leg keeps its own
   band and optic (wide 1.5–4 km, wide 4–8 km, narrow 8–13.6 km) and sweeps only the part of the box
   inside it. Consequence: **a mark box entirely nearer than 1.5 km gives the sight nothing**, so the
   sight is not used and eyes/binoculars work it. Chosen to keep the cycle's optic/range pairing.
2. **The immediate "look" path is unchanged.** "look two o'clock" with OBSERV already on but the
   gyros still aligning (said within ~10–13 s of "observ on") still starts at once and can sweep
   blind. Gating it would mean rewriting 15 existing tests that use `sight_phase_is_sighting = True`
   to mean "OBSERV on" (an escalation trigger), so it is left and reported.
3. **`check_rules.py` unchanged**: its dry run covers trigger handlers only; this item adds no
   trigger handler (Amendment 2 dropped it).
4. **The plan's `point.sight` changes (D2), `point.scan_active` (D7) and the observ-on trigger
   handler were not built** — superseded by Amendment 2, as planned.

## Tests

- New: `tests/test_sight_serves_the_scan.py` (15), `tests/test_deferred_look_waits_for_alignment.py`
  (9); `tests/test_rule_scan_mark.py` +5 recommend/no-recommend cases.
- Existing tests touched (behaviour change by U1/E2):
  - `test_crew_console.py::test_drain_pending_point_request_waits_for_sighting_phase` — one line
    sets `sight_aligned = True` before the drain.
  - `test_rule_scan_mark.py` `_run` gains a `setup` hook defaulting to OBSERV ready, so the two
    existing readback tests keep asserting the plain "scanning mark 3.".
- Checks: ruff format/check, `mypy --strict` (110 files), `fast-tests.sh body-layer` 3373 passed.
- **Flaky, pre-existing**: `test_body.py::test_crew_text_poll_loop_survives_a_raising_poll_and_keeps_going`
  failed 3 times under `fast-tests.sh` and then passed (and passes alone and in the full suite on
  this branch). It asserts exactly one observation while allowing two or more polls before
  `stop_event` lands — racy by construction. Not caused by this change as far as tested; worth a
  backlog line.

## Pruned comments
- `body.py`: the `[[BL-B80]]` cap comment shortened (its lamp/one-poll-lag half moved with the code
  above `decide_optic`); `_sight_commanded_sector` docstring's "multi-leg not handled" sentence
  replaced (now false).
