# AC-9 Mi-8 performance and security review

**Performance & Security · APPROVED · 7efc08ebc0e81e7a401586f3b69e16b92b7ac42a**

- **Performance approved.** The connected Mi-8 frame callback reads ownship identity, looks up the device once, and reads two cockpit arguments. A Lua 5.1 stub exercise with 12,000 steady frames counted one initial send. Transition and reconnect tests confirm when the sender resumes. Radio discovery runs on the existing worker outside its condition lock. It allows one in-flight read with the existing socket timeout, retries on worker wake, and caches success per mission. Queues and thread count retain their current bounds.
- **Security approved.** The Export listener retains its loopback default. The existing HTTP reads and playback path use the current typed PTT snapshot. The Mi-8 route requires the explicit source, a finite timestamp and two in-range trigger values. Cockpit loss, a session marker and TCP disconnect revoke the route. Playback still checks the requested frequency, and a delayed channel read cannot seed a different mission receipt. No new listeners, dependencies or dynamic execution paths.
- Independently passed 39 aircraft PTT/Lua tests and 40 body radio worker/retune tests, including malformed observation rejection, held-trigger disconnect, legacy SPU-8, wrong-frequency playback rejection and stale discovery. The accepted-items ledger and diff whitespace check passed.

Lua call counts measure the stubbed path. DCS native frame time, pause behavior, right-seat input and live sound remain unverified.

Next action is independent DoD.
