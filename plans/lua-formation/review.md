# Lua formation controls

Reviewer verdict **APPROVED** at `01e190fc68f489efc4a90f27cc3d140db8638caf`. Code under review is `7cf79bb5637dab0d4a2803bfa6e1ce37e23937b2`.

## Verification

- Native formation writes update Lua readback on acceptance and coalesce to the latest pending preset for delivery by the crew poll. The actual Lua fixture reads back each of three writes and verifies zero sends during dispatch and one send on the poll.
- Radio delivery retains its success and failure readbacks. Success supersedes a pending older Lua preset, failure leaves it pending, and a Lua write during radio transport retains its newer request. Mission changes, roster changes, link loss and stop discard queued Lua sends based on the applicable flight scope.
- Independently ran the formation, radio, lifecycle and flight-control tests at this revision (154 passed) and checked Git whitespace. The correction changes the manager, focused tests and API description. The aircraft source remains at its previously approved state. The terrain-floor regression failed on the old hook and passed on the corrected hook, with 131 schema and hook tests passing. Live DCS was outside this review.

Next action is performance and security re-review.
