# WM-M12 — self-review

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role:** self-review (non-agentic workflow). It does not replace an independent review or DoD.
- **Revision:** `feature/wm-b21`, S1–S5 plus the review fix below.
- **Verdict:** pass, with the risks below open until the P1 flight.

## Findings

| # | Finding | Resolution |
|---|---|---|
| R1 | One failed engine point leaves its cell uncovered; the cell stays at the head of the queue and stalls gathering. | Fixed: such a cell is skipped for the session; a later session asks again. Test `test_loop_moves_on_from_a_cell_with_a_failed_point`. |
| R2 | `test_wingman_status_telemetry` failed locally (from main): it fell back to Lua 5.5 `lua`. | Fixed: Lua 5.1 or LuaJIT only, as DCS runs 5.1. |

## Full suites (at `faab5bae`)

dcs-coords 58, world-model 642, launcher 9, body-layer 5,202 passed. aircraft-layer 2,394 passed,
1 failed: `test_flight_control_one_law_gate` differs at the 12th decimal (`-0.885458250475628` vs
`-0.885458250476649`) under local LuaJIT. It reads only flight-law files this branch does not touch,
so the failure is not from this branch and is left to its owner.

## Decisions met

| ID | Evidence |
|---|---|
| M1 | Call size and rate are tuning values: Hook floor 0.25 s, gatherer `--interval-s` (default 1 s), leaf depth 4. |
| M2 ahead first | `test_queue_starts_at_the_lead_point_ahead`, `test_cells_ahead_come_first` (north and south) |
| M4 throttle by depth | `test_throttle_goes_deeper_after_two_slow_answers_in_a_row`, `test_throttle_comes_back_once_whole_leaves_fit_again`, `test_throttle_near_the_budget_stays_deep`, `test_loop_asks_for_leaf_parts_when_calls_are_slow`, `test_loop_finishes_a_split_leaf_in_parts_then_asks_whole_leaves`, `test_a_leaf_is_done_once_all_nine_parts_are` |
| M3 cold start, own cell first | `test_cold_start_begins_with_the_players_own_cell`, `test_loop_on_a_cold_start_gathers_the_players_cell_first` |
| M2 drop far, back when near | `test_far_cells_drop_out_and_come_back_when_near`, `test_every_queued_cell_is_within_the_radius` |
| M2 covered never asked again | `test_queried_cells_are_never_queued`, `test_loop_on_a_cold_start_gathers_the_players_cell_first` |
| End to end (world-model side) | `test_describe_position_answers_from_gathered_cells` (API answers `source: probe`) |

## Risk surfaces

- **Frame cost (open, P1):** a depth-4 cell is 144–169 points × 2 engine calls. Using P0's per-point
  `getHeight` cost, and if `getSurfaceType` costs the same (unmeasured), that is about 0.4 ms warm
  and 3 ms cold, above the 2 ms budget when cold. The throttle (M4) then asks 410 m parts of about
  17 points, about 0.3 ms cold by the same estimate.
  The bridge time is logged per call (Hook and gatherer).
- **Security:** request bounded in the collector (body ≤ 4 KiB, ≤ 32 runs, ≤ 256 points, integer
  indices) and again in Lua (whole request refused on any bad field). The splice is `%d` only; the
  answer is parsed strictly. Theatre is checked against the registry before any path is built.
- **Host cost (Mac):** queue rebuild 4 ms warm, 50 ms on first use of a 33 km cell; with 2,200
  cells stored, 200 leaves of them in parts, 3.7 ms warm, 20 ms first; lattice runs 0.2 ms per cell.
- **Not verified live:** the Hook op has run only in a stubbed Lua harness.
