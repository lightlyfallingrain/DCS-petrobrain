# RC-B13 — No cap on the number of distinct mission keys a store/file gets created for

- [ ] **RC-B13 — `mission_layer_stores`/`sheet_stores` grow one entry (and one on-disk file) per
  distinct mission short key that ever completes one successful write, with no upper bound on how
  many distinct keys may exist. A LAN peer that can reach the server can create an unbounded
  number of `mission-layers-<key>.json` / `hq-sheets-<key>.json` files and in-memory store objects
  purely by varying the key across ordinary, well-formed requests.** #status/open

  **Found during Security deep analysis (Mode 2) of `raster-chart-viewer` RC-5 Stages 1-4,
  2026-12-15** (`plans/kneeboard-sync/security-review.md`). New in this batch:
  `mission_layers.py`'s `MissionLayerStore` is wholly new code, and `sheets.py`'s `SheetStore` was
  re-keyed from terrain (a small, server-known set) to mission short key (an open 12-hex-character
  space) in this same batch — before this batch, the number of possible `SheetStore` keys was
  bounded by how many terrains the server was configured with; after it, it is bounded only by how
  many distinct keys a caller sends.

  **Reproduced directly**, 2026-12-15, against a standalone server instance on a scratch state
  dir (never the live server): a single-threaded client issuing one `POST
  /api/v1/missions/<key>/ops` per distinct 12-hex key (body
  `{"ops": [{"op": "add_layer", "layerId": "L2", "name": "x"}]}`, itself a perfectly ordinary,
  valid request — no malformed input, no bound pushed) created 3,000 distinct
  `mission-layers-<key>.json` files in 3.07 s (≈976 req/s from one unparallelized client thread;
  `ThreadingHTTPServer` accepts concurrent connections, so a real attacker is not limited to this
  rate). Reloading a server instance against that same state dir (`_build_mission_layer_stores`,
  which glob-scans and eagerly constructs one `MissionLayerStore` per persisted key **at every
  server restart**) took 0.096 s for the 3,000 stores in this run — cheap at this scale, but
  linear in the number of distinct keys ever successfully written, with no cap and no eviction: the
  cost of every future restart only grows, never shrinks, and transfers whatever disk-growth and
  per-key object overhead a LAN scanner has caused onto the server's own startup path.

  `sheets.py`'s `_handle_create_sheet` (re-keyed this batch) has the identical shape, gated only by
  needing to name a terrain the server has a `32m` fit for — public information any LAN peer can
  read from `GET /terrains` with no further prerequisite.

  **Risk matrix: probability medium** (trivially triggered with ordinary, already-unauthenticated
  write calls — no exploit payload, no malformed input, the "infected machine on the LAN" case
  this project's threat model names), **impact low-medium** (disk growth and ever-increasing
  startup-reload cost over sustained repeated requests — no crash demonstrated at the scale
  measured, no data exposure or corruption, and recovery is a restart plus manual cleanup of the
  spurious files; same general shape as `[[RC-B9]]`'s "resource exhaustion, not data loss" class,
  but unlike `RC-B9` the resource consumed here is **persistent** across restarts rather than
  released when a connection or thread ends).

  **Recommended fix** (cheap, does not need a design change): cap the number of distinct
  mission-key stores a running process will create (a generous number, e.g. a few hundred to a
  couple of thousand — "generous, not measured," the same posture `mission_layers.py`'s own
  per-mission bounds already use), refusing a new key past the cap with a clear error rather than
  creating it; and/or a periodic or startup sweep that drops on-disk files for a key not touched in
  a long time. Not filed as a blocker: no crash or data-loss path, bounded by how much sustained
  traffic an attacker is willing to spend, and this project's single-user LAN threat model already
  accepts a slower class of exhaustion as lower priority than one that crashes or corrupts
  (`[[RC-B8]]`/`[[RC-B9]]`'s own precedent).
