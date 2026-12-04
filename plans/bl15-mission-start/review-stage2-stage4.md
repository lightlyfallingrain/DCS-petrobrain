### Review Summary

Reviewed Stage 4 of `plans/bl15-mission-start/plan-stage2.md` (aircraft-layer: Hook path fields,
collector mission-file read/validate/key, `GET /mission_start/miz`) as built in `5b0fb281`,
`c0df5359`, `31eea844` (diff `git diff c4959cf2 31eea844`, isolated to Stage 4's own files per
`implementation-stage2.md`'s "Stage 4" section). Context: Petrobrain is a hobby add-on for the DCS
World video game; nothing reviewed here controls real hardware.

Checked, all clean: `ruff format --check` / `ruff check` on `src`+`tests`; `mypy --strict` (32
source files); `luac5.1 -p` on every `dcs-export/*.lua`; the `GETGLOBAL` leaked-local check on
`petrobrain-mission-start-hook.lua` specifically (clean -- only `lfs`, `loadfile`, `log`, `net`,
`package`, `pcall`, `require`, `tostring`, `type`); full `pytest aircraft-layer/tests -q` (1868
passed, 2 xfailed); `.claude/scripts/fast-tests.sh aircraft-layer` (1230 passed). (The worktree
carries no `.venv`; a temporary symlink to the main checkout's `.venv` was used for every tool
invocation and removed immediately after each run -- confirmed not staged, `git status --porcelain`
clean throughout.)

The collector/MI key-algorithm parity, the Hook's path-join for mixed/leading-dot Windows paths,
the HTTP surface's 400/404/409 split, and the plan-deviation on the five- vs three-condition
validation split all check out -- detail below. One real defect found by direct reproduction: the
collector's own "never raises" contract on the mission-start receive thread is not actually held for
a corrupted or exotic `.miz`, which is exactly the third-party/community-content attack surface this
stage exists to read.

### Required Fixes

1. **`compute_mission_file_result` can raise, uncaught, and will kill the mission-start receiver
   thread for the rest of the collector process's life** --
   `aircraft-layer/src/collector/mission_file.py:181-194`
   (`_key_from_original_or_fallback`, all three `mission_key_from_bytes(...)` call sites: line 183
   under `if mission_path is None`, line 186 inside the `try`, line 193 in the fallback branch).
   The module's own docstring and `mission_file.py`'s module docstring both state this function
   "**Never raises**"; the `except` clause at line 187 only catches `(MissionFileError,
   zipfile.BadZipFile)`. `_validate_as_mission_zip` (used earlier to accept the temp copy) only
   calls `archive.namelist()`, which succeeds even when an entry's compression method is
   unsupported or the entry is encrypted -- the failure only surfaces when `archive.read(member)`
   actually decompresses it, inside `mission_key_from_bytes`, as `NotImplementedError` ("That
   compression method is not supported") or `RuntimeError` (password-protected entry). Neither is
   caught anywhere in this call chain.

   **Reproduced directly against the real module** (not a hypothetical): a `.miz` whose `mission`
   entry's compression-method field is set to an unsupported value (99) opens and lists cleanly
   (passing `_validate_as_mission_zip`), then crashes `compute_mission_file_result(None,
   temp_path)` with an uncaught `NotImplementedError`.

   `MissionStartReceiver.serve_forever` (`aircraft-layer/src/collector/mission_start_receiver.py`,
   the `while True: ... self._handle_datagram(data)` loop) has **no try/except around
   `_handle_datagram`**, and `_handle_datagram` calls `compute_mission_file_result` with no guard of
   its own. An uncaught exception there propagates out of `serve_forever` and ends the (daemon)
   receiver thread -- silently, with no further log line -- so **every subsequent mission start for
   the rest of the collector process's life stops producing a mission-start event at all** (not just
   a `mission_file_error` on this one mission). This is precisely the "third-party, community-
   authored content is as much an untrusted boundary as a network field" case this project's own
   reviewer memory (`feedback_route_read_missing_isfinite_check.md`) already names for a different
   field type -- here it's exception safety, not a numeric bound, but the same boundary.

   Fix: broaden the `except` at `mission_file.py:187` (and guard the two currently-unguarded calls
   at lines 183 and 193) to also catch decompression-time failures -- at minimum
   `NotImplementedError`, `RuntimeError`, and `EOFError` alongside `zipfile.BadZipFile` -- and route
   a failure on the temp-copy's own fallback call to a `MissionFileResult.error` outcome (there is
   no further fallback once the temp copy itself can't be hashed), not a propagated exception. A
   defense-in-depth option worth adding regardless: wrap `_handle_datagram`'s body (or
   `serve_forever`'s per-iteration call) in a catch-all that logs and continues, so one receiver
   never has a single point of permanent failure from any future unguarded path -- optional on top
   of the required narrower fix above, since the narrower fix addresses the actual defect.

### Optional Refinements

- **Receive-thread cost for a large `.miz` is deliberate per the plan ("read it promptly") but
  unmeasured** -- `compute_mission_file_result` reads and hashes up to 100 MB synchronously on the
  single-threaded receive loop before the next datagram can be processed. Mission-start events are
  one-shot per mission (re)start, not a per-poll feed, so this is very unlikely to matter in
  practice, and Stage 7's own plan text defers Performance review to a batch pass after Stage 6 --
  this is a note for that pass, not a Stage 4 blocker. Worth a line in that pass: wall-clock time to
  read+hash a ~60 MB campaign `.miz` on the actual collector box.
- **The original file's own "oversized" case has no dedicated test.** `_key_from_original_or_fallback`
  catches `MissionFileError` (which `_read_file_bytes_capped` raises for an over-cap original) the
  same way it catches "missing"/"not-a-zip"/"directory", and the fallback behaves identically in
  shape to the tested cases -- so this is very likely already correct, just not explicitly exercised
  by its own parametrize case in `test_fallback_key_computed_from_temp_when_original_is_unusable`.
- **`lfs.currentdir() .. "\\" .. relative` could double a separator** if `lfs.currentdir()` itself
  ever returns a trailing backslash (unconfirmed either way by the probe). Windows tolerates doubled
  separators in practice, and every probed `getMissionFilename()` example (mixed `\`/`/`, including
  one with a doubled `//` from OpenKneeboard's own path-building) is handled correctly by the
  current `gsub`/concatenation, so this is speculative, not observed.

### Judgment on the plan deviation (five- vs. three-condition validation split)

`implementation-stage2.md`'s own "Deviations" section flags this and I traced it independently
before reading that section: the plan's Stage 4 bullet states the original's fallback trigger as
exactly three conditions ("missing, unreadable, or not a valid zip"), and separately the Stage 4
test-list phrase names five conditions ("oversized, non-zip, missing entry, non-`.miz`, directory →
`mission_file_error`, key null"). Applying all five to the original would mean a merely-odd-but-
readable original (e.g. one missing the `mission` member, which `mission_key_from_bytes` already
tolerates by design -- see `mission_key.py`'s and `mission_file.py`'s own docstrings) produces
`mission_file_error`/`key: null` even though the temp copy being served is perfectly valid, which
contradicts the plan's own stated invariant that a readable temp copy always yields a key. The
five-condition list matches the temp copy's own content-validation failure modes exactly (size cap,
zip validity, `mission`-entry presence, `.miz` suffix, regular-file-ness) -- precisely what
`_read_file_bytes_capped` + `_validate_as_mission_zip` check for the temp copy. I read this the same
way the Implementer did and the tests (`test_fallback_key_computed_from_temp_when_original_is_unusable`,
`test_original_missing_mission_entry_does_not_trigger_fallback`,
`test_bad_temp_copy_is_mission_file_error_with_null_key`) exercise exactly this split. **No fix
needed here; the interpretation is correct and was properly flagged rather than silently chosen.**

### Other checks performed (all clean)

- **Collector/MI key-algorithm parity**: `aircraft-layer/src/collector/mission_file.py`'s
  `mission_key_from_bytes` and `mission-interpreter/src/miz/mission_key.py`'s `mission_key` are
  identical in entry order (`mission`, `l10n/DEFAULT/dictionary`, `l10n/DEFAULT/mapResource`),
  missing-member handling (silently skipped, not placeholder-hashed), and hash over the
  **uncompressed** bytes (`zipfile.ZipFile.read()`, which decompresses). Both test files pin the
  identical hex value (`7a425f5639a7d0126b60765bc115858d82a3f4228897f5d22fa89674216f2d45`) for the
  synthetic fixture, and I confirmed byte-for-byte (diffed with a script, not by eye) that
  `aircraft-layer/tests/test_mission_file.py`'s copied `_MISSION_LUA`/`_DICTIONARY_LUA` match
  `mission-interpreter/tests/fixtures/synthetic_mission.py`'s originals verbatim.
- **Hook path-join** (`resolveMissionPath` in `petrobrain-mission-start-hook.lua`): the
  `^%a:[\\/]` drive-letter check correctly passes an already-absolute path through unchanged; the
  `^%.[\\/]+` strip handles both the probe's observed `.\Mods\...` and `./Mods/...` leading forms;
  the resulting `curDir .. "\\" .. relative` concatenation, traced against every probed example path
  (including the one with an internal `quickStart/Syria - Mi-8 - Hot Start.miz` forward-slash
  segment and the campaign path's all-forward-slash form), yields a path Windows opens -- Windows'
  own path APIs accept `/` and `\` interchangeably outside UNC prefixes, which this code never
  constructs.
- **`GET /mission_start/miz` HTTP surface**: `400` (missing/empty `key`) / `404` (nothing cached or
  the cached result errored) / `409` (key doesn't match the current cached result) / `200` +
  `application/zip` + exact cached bytes -- all four outcomes covered by real-server tests in
  `test_mission_start_miz_api.py`, including the unconfigured-cache-defaults-to-404 case. The route
  never parses a collector-computed field back off the wire (`MissionStartEvent.from_dict` never
  sets `mission_key`/`mission_size_bytes`/`mission_file_error` even if a crafted payload names them
  -- confirmed by reading `from_dict` and by its own dedicated test).
- **LAN surface**: the HTTP endpoint takes only a `key` string compared against the cache's own
  computed key -- no filesystem path is ever accepted from an HTTP caller, so there is no path-
  traversal surface here. The only path-controlling input is the loopback-only UDP Hook datagram,
  which is the already-accepted "forged loopback datagram can at most make the collector read/serve
  another `.miz` on the box" risk class from Stage 1 (plan's own Risks section; Security's job to
  re-confirm in the Stage 7 batch pass, not re-litigated here).
- **Size cap**: `MAX_MISSION_FILE_SIZE_BYTES = 100 MiB` enforced by `_read_file_bytes_capped` via
  both an `os.stat` pre-check and a read-past-cap-plus-one-byte check (catches a file that grows
  between `stat` and `read`), applied to both the temp copy and the original. Matches the plan's "6x
  the one measured 16 MB sample" sourcing, independently declared per module-independence.
- **`__main__.py` wiring**: `mission_start_receiver.file_cache` is the same `MissionFileCache`
  instance handed to `TelemetryAPIServer(..., mission_file_cache=...)` -- confirmed by reading the
  wiring, matching the existing `watched_args_cache`/`arg_read_broker` shared-instance pattern.
- **Backward compatibility**: an old Hook with no `mission_path`/`temp_mission_path` fields still
  parses (tested); it degrades to `mission_file_error` set, no crash.
- **Docs**: `aircraft-layer/WORKFLOW.md` and `aircraft-layer/CLAUDE.md` both carry the Stage 4
  channel-inventory update.

### Verdict

NEEDS REVISION -- one required fix (the unguarded decompression-exception path in
`mission_file.py`, which can permanently kill the mission-start receiver thread). Everything else
checked is sound: algorithm parity, HTTP surface, path handling, the documented plan deviation, and
every mechanical check (format/lint/type/Lua-syntax/leaked-global/full-suite/fast-suite) all pass
clean.

### Review Confidence

Full read of every changed file in Stage 4's diff (`mission_file.py`, `mission_start_receiver.py`'s
changed portions, `schema/mission_start.py`, `api/server.py`'s changed portions, `__main__.py`'s
wiring change, the Hook script, and all four touched/added test files), plus the plan, the
Stage-0 probe research note, and `implementation-stage2.md`'s own Stage 4 section. The Required Fix
was not just read but reproduced directly against the real module (a crafted zip, run through
`compute_mission_file_result`, crashes as described). Not independently re-verified: Stages 1-3
(already reviewed separately, `review-stage2-stages1-3.md`) and anything live-DCS-only (no DCS box
reachable from this worktree) -- the mechanical checks above are what a non-live review can cover,
consistent with this subproject's own "live path has no automated test" testing note.
