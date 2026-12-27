# WM-B19 — An implausible `.routes` route is stored as a high-confidence road

- [>] **WM-B19 — a route failing `_directions_plausible` only bumps a counter and is kept.**
  #status/deferred · low priority (user, 2026-12-21) · split out of [[WM-M11]] Stage 5 item 1

  `roadnet/routes.py:156`: a failing route increments `stats.sync_loss_events` and falls through,
  becoming a road with `confidence={"geometry":"high"}`, `position_uncertainty_m=0.0`.
  `store/container.py` documents one real case (road `id=3711`, Latakia store), caught only by a
  separate validation pass.

  Why it matters to the pilot: a misparsed road can become the "nearest road" Petrovich names.

  Takes effect only at the next store rebuild.
