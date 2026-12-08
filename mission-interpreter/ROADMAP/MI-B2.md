# MI-B2 — A malformed `.miz` escapes as `RecursionError`/`TypeError` instead of `MizParseError`

- [x] **MI-B2 — `miz/reader.py:70-79` catches only `SyntaxError`, so two reachable malformed-input
  shapes crash with an unhandled exception instead of this subproject's own parse error.**
  #status/done Filed 2026-10-16 from the whole-subproject security survey
  (`mission-interpreter/research/2026-10-16-security-audit.md`, Findings 2 and 3, bundled because
  they share one fix site).

  | input shape | what happens today |
  |---|---|
  | deeply nested Lua table | the vendored parser (`_vendor/dcs_lua/parse.py`) has no recursion-depth limit → uncaught `RecursionError` |
  | a Lua table with mixed `str`/`int` keys | `_as_ordered_list`'s `sorted(value.keys())` → uncaught `TypeError` |

  **Both are low severity and neither is a vulnerability**: this is an offline tool the pilot runs on
  his own files, and the outcome is a stack trace rather than a wrong Mission Understanding. The fix
  is to catch both alongside `SyntaxError` and re-raise as `MizParseError`.

  **Why it is still worth filing.** This subproject's inputs are the only ones in the project it did
  not write — a third-party sample mission (Bagram) has already been consumed — so *"the user wrote
  every input"* is not true here, and a clean parse error is the difference between a usable message
  and a traceback the pilot has to interpret. The same survey confirmed the genuinely dangerous
  shapes are absent: no `extractall` (so no zip-slip), no `eval`/`pickle`/`yaml.load`, no SSRF
  (both HTTP clients hit fixed localhost URLs, never mission-derived ones).

  **Deliberately not filed**, from the same survey, so the decision is visible rather than
  forgotten: no size cap on individual `.miz` zip-member reads (single-member zip-bomb). Judged not
  worth it at current scope. **Revisited 2026-12-05, filed as [[MI-B5]]**: BL-15 Stage 2 made that
  parser reachable from a live network pipeline rather than only an offline CLI, which changed the
  scope judgment.

  **Exposure raised, not the mechanism, 2026-12-05** (BL-15 Stage 2 security deep analysis,
  `plans/bl15-mission-start/security-deep-analysis-stage2.md`): both exception shapes are now
  reachable from `PUT /missions/{key}`, a LAN-facing endpoint fed automatically from whatever
  mission the user flies, via `mission-interpreter/src/service/runs.py`'s
  `BAD_MISSION_FILE_EXCEPTIONS` (still missing both). Not a process-killer (`ThreadingHTTPServer`
  isolates the one bad request to its own thread) — the request just gets no clean `400` instead
  of a stack trace to stderr. Still low severity, now worth doing rather than merely noted.

  **Fixed on `fix/miz-read-guards`, merged to main 9f61b9b8 (2026-12-08)** (bundled with [[MI-B5]]/[[MI-B6]], one fix site): `read_miz`
  now catches `RecursionError` alongside `SyntaxError` at every `loads(...)` call, and wraps the
  `resolve_dict_keys`/`_build_raw_mission` walk in a `TypeError` catch -- both re-raise as
  `MizParseError`, so `BAD_MISSION_FILE_EXCEPTIONS` needed no change. `plans/miz-read-guards/
  implementation.md` has the detail. Merged to `main` 2026-12-08, DoD PASSED
  (`plans/miz-read-guards/dod-check.md`); covered by
  `test_deeply_nested_mission_table_raises_miz_parse_error` and
  `test_mixed_key_table_raises_miz_parse_error`. No live-flight dependency for this entry on its
  own (an offline parser path), but a normal mission start on Windows exercises it incidentally --
  tagged `#needs-flight` on the batch entry, [[MI-B5]].
