# WB-8 performance and security review

Role: Performance & Security
Assessed revision: `46086dffae6a64c274971b3a4f2a1cfc08365ed7`
Verdict: **APPROVED**

- **Performance — approved.** The radio worker runs registration, transmit, receive and release
  outside the crew tick. The crew thread exchanges bounded queues and roster snapshots, with no
  network wait under the condition lock. It processes finished commands against the active
  roster. The delayed registration, transmit and receive tests now hold the HTTP request open
  and verify that the crew-facing methods still return within 0.5 seconds. The queues are capped
  at 16 outgoing calls and 128 received commands, and shutdown limits the worker join to six
  seconds.
- **Security — approved for the default deployment.** The worker leaves the loopback default and
  HTTP boundary unchanged. Request size, member count and query fields are limited. Registrations
  have capacity and lease bounds, the receive ring retains at most 128 entries, and configured
  upstream URLs stay outside request data. The optional JSONL log contains transmissions by design.

Independently ran 45 passing worker and wingman radio tests on this revision and verified the diff.
The preceding review also ran all four radio service tests. Live DCS timing, Windows playback and
intentionally non-loopback deployments were outside this assessment.
