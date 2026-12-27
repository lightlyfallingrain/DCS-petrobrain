# RA-2 — Mission preset review

- Reviewer checked `5415f76f705ca8276ce5a74bfdfdfec31b568a17`. Verdict **NEEDS REVISION**.
- Required, `mission-interpreter/src/service/server.py`, `_load_route_for_start`. The optional legacy preset backfill can abort an otherwise usable cached mission start. Loopback fault injection showed `POST /missions/{key}/start` disconnects before it replies or announces the mission when the stored mission raises `PermissionError` on read, or writing the preset cache raises `OSError`. Preserve the cached route and mission-start behavior when the optional source or cache update is unavailable. Cover both failure paths.
- Four focused loopback cases and the batch diff whitespace check passed. The keyed result uses the player unit from the existing ownship resolver, restricts presets to authored Mi-24P data, preserves repeated frequencies across channels, and applies the established cockpit numbering. The new response field is additive and known absent maps are empty.
- Next action is implementation and independent recheck of backfill failure compatibility before harvesting the batch.
