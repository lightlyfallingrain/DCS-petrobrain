# WB-5 — Shared belief

Roadmap: `wingbrain/ROADMAP/WB-5.md`. Concept: `docs/concept/wingbrain.md`, "Wingbrain perception,
detection and belief", stage 1. Workflow: non-agentic (self-review only), on
`feature/wb-2-lifecycle` by user direction 2026-12-24.

## Goal

Until wingbrains detect for themselves (`WB-10`), each wingbrain uses Petrovich's belief from the
player's aircraft as its own, so `WB-7` can name a target from it.

## Design

```mermaid
flowchart LR
  P[poll thread] --> R["runner.run_once: store.ingest, store.tick"] --> M[wingbrain_manager.poll]
  S[(Petrovich ContactStore)] -. same object .-> W2["Wingbrain 2 .belief"]
  S -.-> W3["Wingbrain 3 .belief"]
```

- `Wingbrain.belief` is Petrovich's `ContactStore` itself, handed in by `WingbrainManager(belief=)`.
  Same type as WB-10's own per-wingbrain store, so consumers (WB-7 target resolution, reusing
  Petrovich's) do not change when WB-10 replaces it.
- Read-only by contract: a wingbrain never writes it.
- No copy, no lock: the store is updated and the wingbrains tick on the one poll thread, store
  first. The store object survives mission resets (`reset_for_new_mission`).
- Visible: each `/debug/state` wingman entry gains `belief_contacts` (contacts known).
- Knowledge bound: a wingman knows what Petrovich knows, no more (accepted concept stage 1).

## Departures

None. No player-facing change until WB-7.

## Verification

- Tests: wingbrains share the manager's store; `belief_contacts` follows it; no store means 0.
- `subproject-checks.sh body-layer --verify`; full body-layer suite; self-review in `review.md`.
