---
name: project-rc5-kneeboard-sync-unsequenced-ops-id-reuse-silent-drop
description: raster-chart-viewer's RC-5 op-based mission sync (drawing.js sendMissionOps + mission_layers.py apply_ops) sends every mutation as its own unawaited fetch(), with no server protocol_version override (HTTP/1.0, one connection per request) -- a device's own delete_stroke+reused-id add_stroke can arrive out of order and the losing add is dropped with no retry, visibly vanishing from that device's own screen at the next poll
metadata:
  type: project
---

Found reviewing `plans/kneeboard-sync/plan.md` Stages 1-4 (RC-5), `raster-chart-viewer/`, branch
`feature/kneeboard-sync` (review on `review/rc5-kneeboard-sync`, tip `5810d0c5`).

**The pattern worth remembering for the next op-based LWW sync feature in this project:**
client-minted ids that are "next unused among what currently exists" (reused after deleting the
*highest*-numbered item -- `drawing.js`'s `nextStrokeId`/`nextLayerId`, confirmed convention, see
`.claude/agent-memory/implementer/project_raster_chart_viewer_ids_are_reused_after_delete.md`)
combine badly with **unsequenced writes**: every mutation here is its own independent `fetch()`
call (`sendMissionOps`, 8 call sites in `drawing.js`), nothing queues or awaits the previous op
before sending the next, and the server (`server.py`'s `BaseHTTPRequestHandler` subclass) never
sets `protocol_version = "HTTP/1.1"`, so it defaults to HTTP/1.0 -- **every request is its own TCP
connection**, with no ordering guarantee between two fetches issued close together from the same
tab. `ThreadingHTTPServer` then processes them in whichever thread acquires the per-store lock
first, not necessarily send order.

Concretely: undo a stroke (`delete_stroke "S3"`, in flight) then immediately draw a new one that
reuses the freed id (`add_stroke "S3"`, also in flight, since the id is minted from the
already-locally-updated store). If the *add* reaches the server before the *delete*, it is
rejected (`422`, id still present) -- and the client's own `settle()` drops a failed batch from
`missionPending` with **no retry, no rollback**, reasoning (in the code comment) that "the next
poll's snapshot reconciles this device's view either way." It does reconcile -- by making the
user's own new stroke, already shown optimistically, silently disappear at the next poll (~1.5s
later). This is reachable in the single-device, "sequential use in practice" case the plan
explicitly licensed -- it is *not* the two-devices-mint-the-same-id-at-the-same-moment risk the
plan's own "Risks" section already priced in and the user already accepted; it is narrower, same
device, moments apart, via ordinary undo-then-redraw.

**Check for this shape whenever a new feature does client-minted ids + op-based sync + no explicit
send-order guarantee**: (1) are a device's own writes ever sent as more than one unawaited
request close together, (2) does the server give any ordering guarantee across those requests
(keep-alive on one connection would, HTTP/1.0 one-request-per-connection does not), (3) what
happens to a rejected op -- retried, rolled back, or silently dropped with a comment that assumes
the *next* snapshot will fix it (it only fixes it if the state the snapshot reflects still matches
what the client expects, which an id reused moments earlier breaks).

Filed as Required Fix 1 in `plans/kneeboard-sync/review.md`; recommended mitigation is cheap
(sequence a device's own `sendMissionOps` calls via a promise chain so they always *arrive* in the
order they were made) rather than the server-minted-id rework the plan already ruled out as
overkill for this feature.
