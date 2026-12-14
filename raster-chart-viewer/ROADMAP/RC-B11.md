# RC-B11 — Seam-splitting's unindexed piece scan lets one small POST tie up the server for seconds

- [x] **RC-B11 — `sheets.py`'s new seam-splitting (`_parse_mark`'s call to `fit.split_segment` for
  every consecutive polyline-point pair, added this batch for the seam-bending fix) multiplies
  `ChartFit._piece_for_xz`'s unindexed, linear, O(pieces) scan by up to ~1,345 calls per polyline
  segment (65 coarse samples, plus up to 64 bisections of up to 20 steps each), with no cap tying
  this cost to the number of pieces a loaded fit carries. A fit file's own piece count has no
  upper bound either (`chartfit.parse_fit` only checks `len(pieces) > 0`), so a single
  `PUT /api/v1/fits/<terrain>/<tier>` can load on the order of 10,000-18,000 tiny pieces (bounded
  only by `FIT_BODY_MAX_BYTES`, 2 MiB) and a single, tiny, well-formed
  `POST /api/v1/sheets/<id>/marks` polyline can then cost several seconds to low tens of seconds
  of pure CPU time in one request.** #status/done

  **Found during Security deep analysis (Mode 2) of `raster-chart-viewer` RC-4, batch covering
  `7228071a..c2790003` (`plans/hq-chart-layers/security-batch-2.md`). New in this batch** — the
  seam-splitting call in `_parse_mark` does not exist before this range; `_piece_for_xz`'s linear
  scan is pre-existing (Stage 2.5) but was never multiplied by segment count before.

  **Reproduced directly**, 2026-12-14, against a standalone server instance on a scratch state
  dir (never the live server): wrote a fit with a given piece count `N`, each piece a trivial
  identity `AffinePiece` spanning a 10 m slice of DCS x (so pieces tile the x-axis end to end,
  deliberately mirroring the shape a real multi-cell fit already has — nothing here is malformed
  or rejected by any existing check), then `POST`ed one polyline mark zig-zagging between the
  first and last piece.

  | pieces (N) | polyline points sent | request body | server time for one POST |
  |---|---|---|---|
  | 50 | 10 | 191 B | 0.024 s |
  | 5,000 | 200 | 2.9 KB | 4.26 s (aborted early, hit the 1,000-point output cap) |
  | 10,000 | 20 | 341 B | 8.79 s (aborted early, same cap) |
  | 17,000 | 2 (one segment) | 90 B | 0.92 s |
  | 17,800 (near the 2 MiB fit-body cap) | 30 | 496 B | **14.08 s**, a 422 after the cap tripped |

  The last row is the headline: a **496-byte** request, with a fit already on file that itself
  fits the server's own 2 MiB `PUT .../fits` cap, ties up the handling thread for **14 seconds**.
  `ThreadingHTTPServer` gives every request its own OS thread, but pure-Python CPU-bound work
  holds the GIL for the bulk of that time, so concurrent requests on other threads queue up
  behind it — a LAN host (the project's own "infected machine scanning/probing" case) repeating
  this costs it nothing and can keep the single-user viewer unresponsive for as long as it keeps
  sending. The 1,000-output-point cap (`POLYLINE_POINTS_MAX`) that `_parse_mark` already checks
  bounds the *cost in the other direction* — it is what cuts every run above short of actually
  finishing — but it has no relationship to piece count, so it cannot prevent the cost measured
  here; a differently-shaped attack (fewer, larger simulated piece gaps so splits rarely trip the
  per-segment point-adding path) could plausibly sustain close to the full ~1,000-point budget
  at the near-max piece count and run longer still — not measured, since the table above already
  demonstrates the point without needing the absolute worst case.

  **Risk matrix: probability medium** (needs two ordinary, already-unauthenticated write calls —
  pushing a many-piece fit once, then any polyline mark — no exploit payload, nothing malformed;
  the first call could also happen by accident from a legitimate but very dense fit), **impact
  medium** (CPU exhaustion, not data exposure or corruption; on a single-user LAN desk tool this
  means the one real user's browser/tool goes unresponsive for seconds at a time, repeatable
  indefinitely by anyone who can reach the LAN port).

  **Recommended fix** (one or more): cap `len(pieces)` in `chartfit.parse_fit` to a bound in
  keeping with the real fit shape (`raster-chart-viewer/CLAUDE.md`'s own Syria 32 m fit is 124
  cells → low hundreds of pieces, not tens of thousands); and/or give `ChartFit` a spatial index
  (sort pieces by `x_min` once at load and binary-search, or similar) so `_piece_for_xz` is
  O(log pieces) instead of O(pieces); and/or bound the total number of `_piece_for_xz` calls
  `split_segment`/`_parse_mark` may spend on one request, independent of how many points that
  leaves in the output.

  **Fixed 2026-12-14, in the same batch.** A fit may hold at most 1,000 pieces
  (`chartfit.FIT_PIECES_MAX`; Syria has 136), and `split_segment` looks only at the pieces whose box
  touches the segment's. Worst case at the new cap, zig-zagging across all 1,000 pieces until the
  1,000-point limit: 0.7 s, from 14 s. A 1,000-point route on the real Syria fit: 0.06 s, from 2.3 s.
