## Security Deep Analysis: BL-15 Stage 2 (mi-autostart)

**Batch:** Stages 1-6, commit range `050ed4f7..d3c1cfb0`

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; nothing here
controls real hardware. Single-player, LAN-only threat model (user direction 2026-11-28): a LAN peer
sending Petrobrain a well-formed command is a non-issue; only OWASP-style network-security flaws
(injection, unbounded input, resource exhaustion, unauthenticated-does-more-than-its-job,
listeners bound too wide, secrets) are in scope. Player-experience correctness is the Reviewer's
job, not this one.

### Dependency Status

No dependency change. Every new module (`mission-interpreter/src/service/*`, `src/runtime/
route_read.py`, `src/miz/mission_key.py`, `aircraft-layer/src/collector/mission_file.py`,
`body-layer/src/mission_reading_client.py`, `body-layer/src/belief/briefing.py`, world-model's
`--world-model-dir` mode) is stdlib only (`http.server`, `zipfile`, `hashlib`, `urllib.request`),
consistent with every subproject's existing no-new-dependency posture.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `aircraft-layer/src/collector/mission_file.py:102` (`mission_key_from_bytes`), same pattern at `mission-interpreter/src/miz/mission_key.py:62` and `mission-interpreter/src/miz/reader.py:93-94` (`_read_zip_members`) | Decompression (zip) bomb | `archive.read(member)` decompresses the `mission`/`l10n/DEFAULT/dictionary`/`l10n/DEFAULT/mapResource` entries fully into memory with **no check against `ZipInfo.file_size` (the uncompressed size, available before any read) before decompressing**. The only size cap anywhere on this path (`MAX_MISSION_FILE_SIZE_BYTES`/`MAX_MIZ_BODY_BYTES`, both 100 MB) bounds the **compressed** file on disk/wire, not what a crafted entry expands to. A `.miz` with a tiny compressed `mission` entry and a deliberately huge uncompressed size (ordinary single-stream deflate tops out around ~1032:1) can exhaust memory on whichever process reads it. This now runs on **three** machines/threads per mission start, none of them opt-in: (1) the Windows collector's single receive-loop thread, synchronously, for every `onSimulationStart` event (`mission_start_receiver.py`'s `_handle_datagram` → `compute_mission_file_result` → `mission_key_from_bytes`, twice — once validating the temp copy, once keying the original); (2) the MI service's single HTTP-handler thread, synchronously, on `PUT /missions/{key}` (`server.py`'s `_handle_put_mission` → `read_route` → `read_miz` → `_read_zip_members`). Exploit shape: the user flies a third-party/downloaded mission containing a crafted `mission` zip entry; the collector's receive loop and later the MI service both attempt to decompress it, consuming attacker-chosen memory on the box with no cap. Previously flagged informational-only (`.claude/agent-memory/security/project_mission_interpreter_full_audit_2026_10_16.md`, 2026-10-16) when this parser was reached only from a hand-invoked offline CLI over a file the user deliberately chose; **it is now reached automatically, every mission start, from a live network-facing pipeline** (collector UDP receive loop, MI's HTTP `PUT`), which raises it past "not worth it at current scope." | **Should fix before DoD** (not a hard blocker — LAN-only, single-user, requires the user to fly a maliciously crafted mission file, and the collector's own catch-all already prevents a process crash — but it is a real, understood vulnerability class with a cheap fix): before calling `archive.read(member)` anywhere on this path, check `archive.getinfo(member).file_size` against a cap (e.g. a few MB — the real entries measured are ~0.4 MB total on the one real sample) and treat an oversized entry as the same `MissionFileError`/`MizParseError` outcome already used for every other malformed-zip case. Three call sites: `mission_file.py`'s `mission_key_from_bytes`, `miz/mission_key.py`'s `mission_key` (test-only, lowest priority), `miz/reader.py`'s `_read_zip_members`. |
| `mission-interpreter/src/service/runs.py:69-75` (`BAD_MISSION_FILE_EXCEPTIONS`), `mission-interpreter/src/miz/reader.py` (`_as_ordered_list`'s `sorted(value.keys())`, and the vendored `_vendor/dcs_lua/parse.py` Lua parser with no recursion-depth limit) | Unhandled exception on malformed input at a network boundary | Confirmed still present (unchanged from the 2026-10-16 audit's finding 2/3): a deeply-nested malformed Lua table in the `mission` entry raises an uncaught `RecursionError`; a Lua table with mixed string/int keys at a point `_as_ordered_list` sorts raises an uncaught `TypeError`. Neither is in `BAD_MISSION_FILE_EXCEPTIONS`, so `service/server.py`'s `_handle_put_mission` does not catch either — the exception propagates out of the HTTP handler. `ThreadingHTTPServer`'s per-connection threading means this does not take the whole service down (another request on another thread is unaffected), but the one request gets no clean JSON error response and the traceback goes to stderr. This is the same gap the 2026-10-16 audit rated low ("single-user offline CLI, crash only") specifically because it was CLI-only then; **it is now reachable from `PUT /missions/{key}`, a LAN-facing endpoint fed automatically from whatever mission the user flies**, which changes the exposure (not the mechanism) enough to record here rather than silently let the old "low, CLI-only" rating stand unreviewed. | **Low — note, do not block.** One-line fix already known (add `RecursionError`, `TypeError` to `BAD_MISSION_FILE_EXCEPTIONS`, or more precisely to `miz/reader.py`'s own parse try/except so `MizParseError` is what ever leaves that module); low severity because the service survives and the collector-side `mission_file.py`'s own `_DECOMPRESSION_ERRORS` set is the correct precedent for what "broaden the caught set" should look like here too. |
| `mission-interpreter/src/service/server.py:_read_body`, `aircraft-layer/src/api/server.py` mission-start-miz path, `body-layer/src/aircraft_client.py:get_mission_file` | `Content-Length` handling / unbounded response read | **Confirmed clean on the new surfaces.** `service/server.py._read_body` validates `Content-Length` before touching `rfile` and caps it at `MAX_MIZ_BODY_BYTES` (100 MB) before reading — does not trust a lying header past the cap, does not read unbounded. `aircraft_client.get_mission_file` independently re-validates the response size against its own cap while streaming (`response.read(_MISSION_FILE_MAX_BYTES + 1)`), explicitly not trusting the collector's own `Content-Length`/cap as a sufficient guarantee — the right posture for a cross-process boundary. | None. |
| `world-model/src/api/server.py` (`_TheatreConnectionCache.resolve`, new `--world-model-dir` mode) | Path/SQLite-URI injection from an unsanitised field | **Confirmed clean**, same guard the project's own memory already documents (`project_mission_theatre_field_unsanitized_into_path_and_sqlite_uri`): `theatre` is checked against `coordinates.projections.THEATRE_PROJECTIONS`' known keys *before* it is ever used to build `<dir>/<theatre.lower()>-full.sqlite` — an arbitrary/path-shaped `theatre` string is rejected with `400` before any path is built, confirmed by `tests/test_api_multi_theatre.py`'s own "path-shaped theatre string rejected before any path is built" test named in the plan. | None. |
| `mission-interpreter/src/service/store.py` (`ReadingStore._key_dir`), `mission-interpreter/src/service/server.py` (`is_valid_key`) | Path traversal via an untrusted key | **Confirmed clean.** Every public `ReadingStore` method routes through `_key_dir`, which raises unless the key matches `^[0-9a-f]{64}$` — a malformed key can never reach `Path` concatenation. `server.py`'s handlers all call `is_valid_key` before touching `store`/`manager`. No `../`-shaped or absolute-path key can escape `--readings-dir`. | None. |
| `body-layer/src/mission_reading_client.py`, `belief/mission_phase.py`, `belief/briefing.py` | `NaN`/`Infinity` from `json.loads` on untrusted MI output | **Confirmed clean**, and explicitly done because of a prior review finding on this same plan (`.claude/agent-memory/reviewer/feedback_route_read_missing_isfinite_check.md`): every `x`/`y` crossing the MI service's wire is `math.isfinite`-checked at parse, treated as a parse failure (whole reading rejected), never silently defaulted. | None. |
| `aircraft-layer/src/collector/mission_file.py` / `src/collector/mission_start_receiver.py` | Read-only file access, collector opens only Hook-reported paths | **Confirmed clean**, same accepted risk class as the Stage 1 forged-loopback-datagram note (plan, "Security re-confirms"): the collector only opens regular `*.miz` files under the size cap, read-only, named by the latest event; a forged loopback datagram can at most make the collector serve a different local `.miz` file over the LAN — within this project's stated non-issue for "a LAN peer sending a well-formed command," and no write path exists here at all. | None (re-confirmed, not re-litigated). |
| `mission-interpreter/src/service/server.py` (no auth on `PUT`/`POST`) | Unauthenticated command/data acceptance | **Out of scope by standing rule** (user direction 2026-11-28): a LAN peer PUTting a `.miz` under a key, or POSTing `full`/`cancel`/`finish-without-answers`, is the accepted shape of this project's command surface, not a finding. | None. |

### Verdict

**APPROVED.**

Nothing found is a confirmed exploitable vulnerability or a probable risk severe enough to block
DoD on a single-user LAN project. The decompression-bomb finding is real and the fix is cheap, but
exploitation requires the user to fly a deliberately crafted mission file, matches this project's
own stated low-but-nonzero "malicious code in a downloaded mission" risk class rather than a network
peer attacking the service directly, and the collector's defense-in-depth (the `_handle_datagram`
try/except added this stage) already prevents it from being a process-killing DoS — it would show
up as a slow/memory-heavy mission-start event, not a crashed service. Recommending the fix now
rather than deferring, since the call sites and the exact shape of the check are already identified
here and in the 2026-10-16 audit.

### Required Fixes (if any)

None blocking. Recommended, not required for DoD:

1. **Decompression-bomb guard** — check `archive.getinfo(member).file_size` against a small cap
   (a few MB) before `archive.read(member)` in `aircraft-layer/src/collector/mission_file.py`
   (`mission_key_from_bytes`) and `mission-interpreter/src/miz/reader.py` (`_read_zip_members`);
   lowest priority at `mission-interpreter/src/miz/mission_key.py` (test-only, no runtime caller).
2. **Broaden the caught-exception set** for a malformed `.miz`'s Lua parse — add `RecursionError`
   and `TypeError` to `mission-interpreter/src/service/runs.py`'s `BAD_MISSION_FILE_EXCEPTIONS` (or
   catch them inside `miz/reader.py` and re-raise as `MizParseError`), so `PUT /missions/{key}`
   answers a clean `400` instead of letting the exception leave the HTTP handler unhandled.

### Filed as backlog items

- **[[MI-B5]]** (newly minted, `mission-interpreter/ROADMAP/MI-B5.md`) — decompression-bomb guard
  on `.miz` zip-member reads (collector + MI reader; the bytes-size cap only bounds the compressed
  file, not what a member expands to). This is the exact risk `[[MI-B2]]` (below) already named
  and explicitly declined to file on 2026-10-16 ("judged not worth it at current scope") when the
  parser ran only from an offline CLI — filed for real now that BL-15 Stage 2 put it on a live
  network pipeline.
- **[[MI-B2]]** (pre-existing, `mission-interpreter/ROADMAP/MI-B2.md`, filed 2026-10-16) — the
  broaden-`BAD_MISSION_FILE_EXCEPTIONS` fix (`RecursionError`, `TypeError`) is already tracked
  there; amended today with a note that `PUT /missions/{key}` raised its exposure from "offline
  CLI" to "LAN-facing endpoint," so it is no longer merely a low-priority nice-to-have.

### Passed to Reviewer

None — no player-experience/correctness issue was observed in this pass; everything above is a
security/robustness finding in its own right.
