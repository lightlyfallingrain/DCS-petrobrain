# WB-15 performance and security review

- **Role** Performance & Security
- **Revision** Runtime `09846aa3`, reviewed at `ecadaebf` against `d2e67da7`.
- **Verdict** NEEDS REVISION. Performance approved. Security approved. Active-run integrity requires a fix.

A timed-out mission start can activate after a newer start and erase its bingo setting. Body Layer serializes start requests, but its HTTP timeout only ends the client wait. Mission Interpreter activates in `_respond_mission_start` after route I/O, so a delayed older handler still rotates the current token after a newer start succeeds. I reproduced this with the threaded loopback service by holding the first same-key `POST /start` in the route read, timing out its requester, starting the newer run and saving 300 kg, then releasing the first handler. The settings GET with the newer token returned 409 and the briefing reported a different token with an unset value. Body Layer retained the newer token, leaving it unable to read any subsequent settings. Fence activation itself before or across the server work, preserve the existing run on failed starts, and add an overlapping-start regression.

The new settings GET uses an in-memory lookup under the existing lock. Body Layer polls asynchronously with one in-flight request and bounded responses. The browser coalesces writes, reads only local stored briefing data on save, and retries at most one matching revision conflict. The service revalidates the run and revision atomically at setting commit. Write bodies are capped at 256 bytes and values are validated before conversion. The new route follows the existing trusted LAN service exposure and adds no dependency, credential, or execution interface.

Two loopback setting tests, three JavaScript tests, and 68 focused Body Layer tests passed. Diff whitespace check passed. The new mission-start ordering case used a synthetic delayed route read and exercised the real HTTP service. Live browser, DCS, and network load were not measured.

**Next action** Fix delayed mission activation ordering, then independently re-review and reassess risk.
