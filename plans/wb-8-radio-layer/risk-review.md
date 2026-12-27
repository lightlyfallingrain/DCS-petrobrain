# WB-8 performance and security review

Role: Performance & Security
Assessed revision: `316ab5f6186a8b0252475611fc9adfc092ba1406`
Verdict: **NEEDS REVISION**

- **Performance — needs revision.** `body.py` invokes `RadioClient.poll` on the shared crew
  poll thread before trigger processing. Registration and receive can each wait for a one-second
  socket timeout. A local HTTP test double answering both requests after 0.9 seconds held that
  caller for 1.824 seconds. This exceeds the default one-second crew cadence and delays unrelated
  crew work. Isolate radio I/O from the crew tick and apply completed commands on the crew thread.
  Verify with a delayed or unavailable radio service. Wingman synthesis already runs separately.
- **Security — approved for the default deployment.** The new service binds to loopback by
  default. It trusts callers that can reach it. The HTTP handler limits request size, member
  count and query fields. Registrations have capacity and lease bounds, the receive ring retains
  at most 128 entries, and configured upstream URLs stay outside request data. The optional
  JSONL log contains transmissions by design. Four radio tests and the diff check passed.

Live DCS timing, Windows playback and intentionally non-loopback deployments were outside this
assessment.
