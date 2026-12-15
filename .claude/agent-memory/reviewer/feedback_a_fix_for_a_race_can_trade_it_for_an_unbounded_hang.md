---
name: feedback_a_fix_for_a_race_can_trade_it_for_an_unbounded_hang
description: Serializing concurrent fetches to close an ordering race can introduce an unbounded head-of-line block if no task in the queue has a timeout -- check every review-fix diff for what the fix itself newly depends on (here, a never-settling promise), not only whether it closes the hole it was asked to close.
metadata:
  type: feedback
---

RC-5 kneeboard-sync, review-fix round (raster-chart-viewer, `drawing.js`'s `makeSequentialQueue`,
2026-12-15). Round 1 found a real ordering race: every `sendMissionOps` call was its own
independent, unawaited `fetch()`, so an undo (`delete_stroke` on the highest id) and an immediate
redraw reusing that id could arrive at the server out of send order. The Implementer's fix —
sequence a device's own ops through a FIFO promise queue, waiting for each response before sending
the next — correctly closes that race. It also introduces a new, reachable hazard the dispatch
prompt explicitly asked me to check for and the Implementer did not address: `fetch()` has no
default timeout, and nothing in this codebase sets one (`grep -n "AbortController\|signal:\|
timeout"` over every `static/*.js` file returns nothing, in either round). This project already had
an open backlog item (`RC-B9`) describing the server-side half of exactly this failure mode — no
socket read timeout, so an incomplete request from a flaky connection blocks a server thread
indefinitely. Put the two together: before the fix, a hung request stranded only *that one batch*;
after the fix, every later edit from the same device queues up behind it and is never even sent,
silently, for as long as the hang lasts -- which for this failure mode is unbounded. The exact
scenario ("tablet on flaky Wi-Fi in flight") is this project's own named normal-use case, not an
edge case.

**Why this one, who found it:** this was not reading-alone; the dispatch prompt that launched this
re-review named the question directly ("can one hung/slow request stall every later edit from that
device indefinitely"), because the orchestrator anticipated the trade before I did. Credit where
due -- but the checklist item generalizes past this one dispatch.

**How to apply:** whenever a review-fix round closes a race by adding ordering/serialization
(a queue, a lock, an await-before-next), ask the converse question before approving: what happens
to every *subsequent* operation if *this* one never completes? A promise-based queue with no
per-task timeout turns "one op can be lost" into "every later op silently stalls" the moment one
task never settles. Check for an existing timeout/abort pattern in the codebase first (there was
none here) before accepting the gap as pre-existing-and-out-of-scope -- a fix that adds a new
blocking dependency is new scope, even if the queue mechanism itself is small. Grep the whole
touched file (not just the new function) for `timeout`/`AbortController`/`signal:` as a standing
check whenever reviewing a new serialization/queueing mechanism over network calls.
