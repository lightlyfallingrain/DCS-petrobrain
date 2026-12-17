---
name: cache shortcut skips the request's side effects
description: MI-B14 — a client-side "already have it, skip the upload" check also skipped every per-start side effect the upload's handler ran (current mission, --rebuild, airborne reset); check what a skipped request *does*, not only what it returns
type: project
---

MI-B14 (2026-12-17, DCS World video game add-on): body-layer's `_fetch_route` did
`GET /readings/{key}` and skipped `PUT /missions/{key}` when MI already had the route. The PUT was
the **only** caller of `announce_mission_start`, `clear_for_rebuild` and `airborne.discard`, so a
known mission never became MI's current one after an MI restart (brief page 404 "no mission has
started yet").

**How to apply:** when a symptom is "state X never set" and the setter lives in a request handler,
list every client-side condition that skips that request. A read-before-write optimisation that
returns the same *data* can still drop the write's *events*. The fix shape that worked: split the
event (a body-less start call, always sent) from the payload (the upload, only on 404).

Same family as DoD's `project_recurring_stale_state_on_transition.md`.
