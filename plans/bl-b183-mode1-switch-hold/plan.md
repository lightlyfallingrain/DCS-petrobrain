# BL-B183 — Mode 1 holds SAU, stops and dampers OFF

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.
Roadmap: `body-layer/ROADMAP/BL-B183.md`. Workflow: non-agentic, self-review (user, 2026-12-28).
Base: `main` at `252246b0`.

## Design

```
poll: fd_mode edge into m1 ──► enqueue table "mode1-hold-entry"   (all OFF)
      fd_mode == m1, no hold table queued, retry interval passed
          readback (watched-args feed) ──► items read ON ──► enqueue "mode1-hold-correct"
      fd_mode edge into off from m1/m2/taking ──► enqueue "mode1-hold-handover" (all ON except B)
```

- Pure logic in `belief/mode1_switch_hold.py`: rows for entry, handover and correction; which items
  read ON; whether a hold table is still queued. `body.py` wires it at the existing
  `controls_to_petrovich_edge` / `controls_to_player_edge` sites and enqueues through the existing
  effector engine (`make_effector_table` + `enqueue_table`), the same path Lua rule tables take.
- Readback: the continuous watched-args feed. Code-required polled args, the 9K113 precedent
  (`REQUIRED_POLLED_ARGS`), joined when the aircraft has equipment `flight_mode1`: SAU channel ON lamps
  and the switch args of `p_spuu_power`, `p_pedal_damper`, `p_pedal_damper_op`.
- SAU channel state: green ON lamps H 279, K 281, T 294, B 296 (DCS-BIOS `Mi-24P.lua`, third-party,
  not checked against the local install). A channel is pressed OFF only when its lamp reads lit.
- Dampers sit under covers: OFF = cover open, damper off; ON = damper on, cover closed (the
  existing seat-pilot order). New effectors `p_pedal_damper_op` (arg 667) and
  `p_pedal_damper_op_cover` (arg 666) from `switch-reference.md`.
- `MODE1_HOLD_RETRY_S` (tuning, 2.0 s, 0.5–10 s): minimum gap between corrections.
- Only aircraft with `flight_mode1` and every needed effector in its registry; otherwise nothing.
- `switches.lua`: `controls-to-petrovich` and `controls-to-player` handlers removed; `seat-pilot` stays.

## Checks

- Unit tests for the module: entry/handover/correction rows, lamp and switch readback, missing
  readback, pending-table check.
- `body.py` wiring tests: entry and handover tables enqueue on the edges; a correction enqueues for an
  item read ON in mode 1 and not outside it; no correction while a hold table is queued.
- `switches.lua` tests updated; generated tuning defaults; full body-layer suite.

## Risks

- Lamp args are third-party evidence. Wrong lamps → corrections never fire (entry and handover still
  do). Live check when you next fly mode 1.
- Whether a click on an operator-seat switch works while you sit in the pilot seat (and the
  reverse) is unverified.
