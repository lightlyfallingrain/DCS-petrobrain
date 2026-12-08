## Security Deep Analysis: miz-read-guards

**Batch:** one stage, commit range `49afe1b8..63e688e4`

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; nothing here
controls real hardware. Single-player, LAN-only threat model (user direction 2026-11-28): a LAN
peer sending Petrobrain a well-formed command is a non-issue; only OWASP-style network-security
flaws (injection, unbounded input, resource exhaustion, unauthenticated-does-more-than-its-job,
listeners bound too wide, secrets) are in scope. Player-experience correctness is the Reviewer's
job, not this one.

### Dependency Status

No dependency change. Stdlib only (`zipfile`, `zlib`, `hashlib`, `io`, `os`, `stat`).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `mission-interpreter/src/miz/reader.py:118-163` (`read_capped_zip_member`) | Decompression-bomb guard, closing [[MI-B5]] | **Closes the finding, including the lying-header case.** Confirmed by reading the code: a `ZipInfo.file_size` pre-check (fast path for the honest case) is followed by `archive.open(name).read(cap + 1)` — a bounded read, which per the implementation note bounds memory via zlib's own `max_length` regardless of what the header declares. This is the correct fix for the bug the implementer found in `archive.read(member)` (unbounded `n=-1`, which the implementer measured as still decompressing the full real payload against a lying header before raising on CRC mismatch). `_read_zip_members` routes all four read members (`mission`, `dictionary`, `theatre`, `mapResource`) through this helper via `_read_capped_text_member`. No remaining `archive.read(member)` call exists anywhere on this file, or in `aircraft-layer/src/collector/mission_file.py`, or in the test-only `mission-interpreter/src/miz/mission_key.py` — grepped `\.read(` and `zipfile.ZipFile`/`\.open(` across both subprojects' `src/`; every zip-member read goes through one of the three (independent, module-boundary-respecting) capped helpers. | None. |
| `mission-interpreter/src/miz/reader.py:174-223` (`read_miz`) | Escaping `RecursionError`/`TypeError`, closing [[MI-B2]] | **Closes the finding.** `RecursionError` is now caught alongside `SyntaxError` at all three `loads(...)` call sites (mission, dictionary, mapResource); the `resolve_dict_keys`/`_build_raw_mission` walk is wrapped in a `TypeError` catch. Both re-raise as `MizParseError`, already in `service/runs.py`'s `BAD_MISSION_FILE_EXCEPTIONS`, so no change was needed there — confirmed correct, since the fix moved the exception shape rather than the catching tuple. | None. |
| `mission-interpreter/src/service/server.py:267-304` (`_handle_get_brief_image`) | No size cap + narrow `except`, closing [[MI-B6]] | **Closes the finding.** Reuses `read_capped_zip_member` with `MAX_IMAGE_MEMBER_BYTES` (64 MB) in place of `archive.read(member)`; `except (FileNotFoundError, zipfile.BadZipFile, MizParseError)` now folds every decompression-time failure (`zlib.error`, `RuntimeError`, `NotImplementedError`) and an oversized entry into the one new type, `MizParseError`, which the helper already raises for all of them — narrower in element count than the ROADMAP entry's own proposed tuple, but covers the identical set of outcomes. Confirmed by reading `read_capped_zip_member`'s own `_DECOMPRESSION_ERRORS` tuple and the handler's call site together. | None. |
| `mission-interpreter/src/miz/reader.py:81-89`, `aircraft-layer/src/collector/mission_file.py:71` | Per-request cumulative memory from several capped members, each near its own cap | **Not a new vulnerability — this is the fix's own worst case, and it is bounded, not open-ended.** A single `PUT /missions/{key}` now reads up to four capped members (`mission`, `dictionary`, `theatre`, `mapResource`, each ≤ 32 MB) sequentially on the one HTTP-handler thread — a worst-case ≤128 MB transient, versus the prior unbounded exposure. The collector's `mission_key_from_bytes` similarly bounds at ≤96 MB (three members × 32 MB) per mission-start event, on top of the pre-existing 100 MB whole-file cap it already validates against first. This is strictly better than what existed before the fix (no cap at all) and the cap values are justified by real measurement (`plans/miz-read-guards/implementation.md`, five real sample missions, largest Lua member 2.52 MB) with ~12x headroom — a first cut, explicitly flagged as revisitable in the plan's own "Open / for the next reader" section. | None — informational, not a regression. |
| `mission-interpreter/src/service/server.py:267-304` (`_handle_get_brief_image`) | Repeated 64 MB decompression per `GET`, no per-endpoint rate/concurrency limit | **Bounded, and consistent with this project's existing posture elsewhere, not a new gap this fix introduces.** [[MI-B6]]'s own filed wording already named this endpoint as "repeatable via GET... the pilot/LAN peer that calls this route repeatedly... pays the decompression cost each time" — true before and after this fix, the only change being that each call is now capped at 64 MB instead of unbounded. `ThreadingHTTPServer` gives each connection its own thread with no server-side concurrency cap, so a LAN peer opening many concurrent connections could in principle sum several ×64 MB — but that is a property of every handler on this `ThreadingHTTPServer` (every other security pass on this service has used "isolates the one bad request to its own thread" as the standing mitigation for a single request's cost, not as a statement that concurrent-request flooding is out of scope), not something this fix adds or could reasonably be asked to fix at this fix's scope. No endpoint on this service rate-limits by peer today. | Not filed as a new item against this fix (it is [[MI-B6]]'s own already-accepted shape, now bounded rather than unbounded); if the project wants a general concurrent-connection/memory cap on `ThreadingHTTPServer`-based services, that is a cross-subproject infrastructure question, not specific to this endpoint — noted here, not filed, since no existing backlog item covers a general `ThreadingHTTPServer` concurrency cap and minting one for a LAN-only, single-user project would be new scope beyond what this batch's findings call for. |
| `mission-interpreter/src/miz/reader.py:118-163`, `aircraft-layer/src/collector/mission_file.py:119-148` | `read_capped_zip_member`'s own `len(data) > cap` check after `handle.read(cap + 1)` | Confirmed correct: the read is deliberately sized `cap + 1` so that exactly-at-cap content passes and over-cap content is caught by the length check, not by truncation silently masquerading as success. Verified by reading the code and the regression test's own assertion. | None. |
| Both fix sites' test suites (`test_reader.py`, `test_service_server.py`, `test_mission_file.py`) | Regression coverage for the lying-header case | Confirmed present and correctly shaped: `test_read_capped_zip_member_bounds_memory_against_a_lying_header` patches both the local-file-header and central-directory uncompressed-size fields of a real zip down to 100 bytes while the real payload is 2 MB, then asserts a cap of 8192 bytes raises `MizParseError` — proving the capped read stops short rather than fully decompressing, without needing `tracemalloc` inside the automated suite (that measurement lives in the implementer's manual investigation, recorded in `plans/miz-read-guards/implementation.md`). Mirrored in `aircraft-layer/tests/test_mission_file.py`. `test_service_server.py` has `test_brief_image_oversized_member_is_404_not_a_crash` and `test_brief_image_unsupported_compression_method_is_404_not_a_crash` for the `GET` image path. | None. |

### Verification note

This worktree has no subproject `.venv` present (each subproject's venv is its own ad hoc
virtualenv, not checked in or shared across worktrees), so the full test/lint/type-check suite was
not re-run here. Verification instead relied on: reading every changed line against the three
ROADMAP findings' own descriptions, grepping both subprojects' `src/` for any remaining
`archive.read(`/`ZipFile.read(` call that bypasses the new capped helpers (none found), and reading
the new tests to confirm they exercise the lying-header case rather than only the honest-oversized
case. `plans/miz-read-guards/implementation.md` records the implementer's own run: mission-interpreter
`ruff format --check`/`ruff check`/`mypy src`/`pytest tests -q` (322 passed, 5 skipped — the usual
gitignored-real-sample skips), aircraft-layer `ruff format --check`/`ruff check`/`mypy src`/
`fast-tests.sh` (46 passed, full untargeted suite not run due to pre-existing slow simulation tests).

### Verdict

**APPROVED**

### Required Fixes (if any)

None.

### Passed to Reviewer

None — no player-experience/correctness issue was observed in this pass; everything above is a
security/robustness finding in its own right.
