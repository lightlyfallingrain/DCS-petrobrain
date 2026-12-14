---
name: rc4-seam-split-piece-scan-cpu-dos
description: RC-4's new polyline seam-splitting multiplies an unindexed O(pieces) ChartFit scan into a measured 14s-CPU single-request DoS -- the pattern (a per-segment loop calling an O(N) lookup N is attacker-growable, N uncapped at the write boundary) to check for anywhere a fit/model file with a list field feeds a per-point/per-segment lookup loop.
metadata:
  type: project
---

RC-4 (raster-chart-viewer) hq-chart-layers, Security batch 2, 2026-12-14
(`plans/hq-chart-layers/security-batch-2.md`, `[[RC-B11]]`).

**What happened.** `sheets.py::_parse_mark`'s new seam-splitting (added this batch, to bend a
polyline route at a fit-piece seam the same way the paper itself does) calls
`chartfit.ChartFit.split_segment` once per consecutive polyline-point pair. `split_segment` takes
65 coarse samples plus up to 64 bisections of 20 steps each (~1,345 calls total) into
`ChartFit._piece_for_xz`, which is a **plain linear scan over `self.pieces`** -- O(pieces), no
index. `chartfit.parse_fit` never caps `len(pieces)`, only checks it is non-empty; piece count is
bounded only by the overall request-body cap (`FIT_BODY_MAX_BYTES`, 2 MiB), which still permits
~17,800 affine pieces.

**Measured, live, standalone server (never the real one)**: a fit with ~17,800 tiny pieces pushed
once via `PUT .../fits` (itself accepted -- nothing about it is malformed), then a single
**496-byte** `POST .../marks` polyline cost **14.08 seconds** of server CPU for that one request.
`ThreadingHTTPServer` gives each request its own thread, but CPU-bound pure-Python work holds the
GIL, so concurrent requests queue up behind it -- this is a real single-user-viewer-goes-unresponsive
DoS, not a theoretical one, and it is in scope under this project's own "memory/CPU exhaustion"
category even though "a LAN peer sending a well-formed command" is explicitly not itself a finding
(root `CLAUDE.md`'s 2026-11-28 rule) -- the distinction is that rule covers *false commands*, not
*resource-exhausting ones*.

**The general pattern to check for, elsewhere in this project or a future one**: a data file
(fit, route, model, whatever) carries a list whose length is bounded only by an overall byte-size
cap, not by its own explicit count cap; and some *other*, later request processes that list inside
a loop that itself iterates per point/segment/frame of a *second* piece of attacker-influenced
input. The two uncapped dimensions multiply. Spotting either list's own cap is not enough --
check what multiplies against it.

**Why this one is "Required Fix" and not backlog, unlike `[[RC-B8]]`/`[[RC-B9]]`** (uncaught
`RecursionError`, no socket timeout, both filed non-blocking at the same site): those two block
*one thread/connection*, bounded, no CPU multiplication, and were pre-existing (never previously
reviewed, this batch didn't make them worse). This one (a) is new code *this batch* introduced
(the feature itself created the cost path -- "a pre-existing issue the feature makes newly
reachable is this feature's finding" still doesn't quite apply since there was no prior issue at
all here, it's wholly new), and (b) saturates the GIL, which is categorically worse than an
I/O-blocked thread (those release the GIL while waiting; CPU-bound pure-Python loops do not, so
every other concurrent request queues behind it too).

See also `[[RC-B9]]`'s own write-up for the "infected LAN host, no special knowledge needed"
framing this project applies to this threat class generally.
