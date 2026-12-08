### Review Summary

Bug-fix branch closing three backlog items (MI-B2, MI-B5, MI-B6) that share one gap: unguarded
`.miz` zip-member reads. No `plan.md` with `U<n>` decisions exists for this branch (a bundled
bug fix, not an Architect-planned feature), so the accepted-items ledger does not apply; the
three roadmap entries themselves were read in full and checked against the diff.

**The central claim was verified independently, not taken on trust.** I read
`read_capped_zip_member`'s docstring and the regression test
(`test_read_capped_zip_member_bounds_memory_against_a_lying_header`) and confirmed by inspection
that a pre-read `ZipInfo.file_size` check alone cannot bound memory against a header that
understates the real size, because `ZipFile.read(name)` is an unbounded (`n=-1`) read that loops
until the decompressor's own EOF — the fix correctly routes every member read through
`ZipFile.open(name).read(cap + 1)` instead, which bounds the zlib decompressor's own
`max_length`. The fast-path `file_size` check is kept only as a cheap optimization for the honest
case, not as the actual bound — this matches what the code does.

**Grepped for stragglers**: every `archive.read(` / `.read(member)` call site in
`mission-interpreter/src` and `aircraft-layer/src/collector` either goes through
`read_capped_zip_member` (mission-interpreter) or `_read_capped_zip_member` (aircraft-layer), or
is a comment/docstring reference to the old unbounded pattern. `runtime/route_read.py`'s
`read_route`/`read_briefing_images` both go through `read_miz`, which is fully capped — no
separate zip-opening path there.

**MI-B2's RecursionError/TypeError reach `bad_mission_file`**: confirmed `read_miz` catches both
at every `loads(...)` call and around the `resolve_dict_keys`/`_build_raw_mission` walk,
re-raising as `MizParseError`, which was already in `service/runs.py`'s
`BAD_MISSION_FILE_EXCEPTIONS` — no change needed there, consistent with the implementation notes.
`test_deeply_nested_mission_table_raises_miz_parse_error` and
`test_mixed_key_table_raises_miz_parse_error` exercise both shapes directly against `read_miz`.

**The image route (`GET /brief/<key>/images/<n>.png`) answers 404 cleanly on every failure
shape** tested: out-of-range index, unknown key, oversized member, unsupported compression
method — all asserted in `test_service_server.py`. `_handle_get_brief_image`'s widened `except
(FileNotFoundError, zipfile.BadZipFile, MizParseError)` is correct: `KeyError` (missing member)
is now raised as `MizParseError` by `read_capped_zip_member` itself (it catches `archive.getinfo`'s
`KeyError` and re-raises), so the call site needed only one new type, not five, matching MI-B6's
own account of the simplification.

**Mission-key hash agreement unaffected**: both subprojects' pinned `_SYNTHETIC_FIXTURE_KEY`
values (`7a425f5639a7d0126b60765bc115858d82a3f4228897f5d22fa89674216f2d45`) are identical and
unchanged by this fix — expected, since the synthetic fixture is well under the new 32 MB cap.

**Judged the flagged choice — `MizMemberTooLargeError(zipfile.BadZipFile)` in aircraft-layer**:
sound. `_DECOMPRESSION_ERRORS` already contains `zipfile.BadZipFile`, and
`_mission_key_from_bytes_safe`'s catch-all is keyed off that tuple, so subclassing means the new
oversized-member case needs no new entry for the existing never-raises fallback to already cover
it — correctly reasoned in the module docstring, and confirmed by reading
`_mission_key_from_bytes_safe` directly (`except _DECOMPRESSION_ERRORS`). mission-interpreter's
sibling site (`read_capped_zip_member`) instead raises its own `MizParseError`, which is the
right choice there since that subproject already has a dedicated parse-error type and
`BAD_MISSION_FILE_EXCEPTIONS` is keyed off it, not off `zipfile.BadZipFile`. Two different, each
locally consistent, choices — not an inconsistency worth flagging.

**Module independence held**: grepped `aircraft-layer/src` for any import of
`mission-interpreter`/`miz` — none found; only comment references citing the sibling
implementation by path, as the existing module docstring's "parallel implementation, not an
import" convention requires.

**Checks, run from inside each subproject**: mission-interpreter (`ruff format --check`,
`ruff check`, `mypy src` strict, `fast-tests.sh` → 140 passed, 5 skipped) and aircraft-layer
(same three plus `fast-tests.sh` → 46 passed) all clean. `.venv` symlinks used to run them were
removed before committing.

No float-from-outside-process parsing is introduced (sizes are `int`, not `float`), no voice
vocabulary touched, no tuning-mechanism applicability (these are security bounds in subprojects
outside body-layer, correctly declared as plain module constants per root `CLAUDE.md`'s "outside
body-layer the loader does not exist," and the implementation notes say so explicitly). No
comment with durable content (a date, a user quote, a sourced measurement) was deleted by this
diff — the only comment/docstring changes are expansions, and the one changed test import line is
mechanical (added names, nothing removed).

### Required Fixes

None.

### Optional Refinements

- `_DECOMPRESSION_ERRORS` in `mission-interpreter/src/miz/reader.py` includes `EOFError` (a
  truncated member), which MI-B6's own roadmap wording didn't name (it asked only for
  `zlib.error`/`RuntimeError`/`NotImplementedError`). This is a strict superset and clearly
  correct — mirrors aircraft-layer's own tuple exactly — just noting the roadmap entry's own "Fix"
  wording is narrower than what shipped, in case a future reader diffs the two literally. (optional)
- The cap values (32 MB / 64 MB) are explicitly flagged in `implementation.md`'s "Open / for the
  next reader" section as a first cut with wide headroom rather than a measured worst case. That
  self-flagging is exactly the right amount of documentation for a bound whose source is "sampled
  across five real missions, not an adversarial worst case" — nothing further needed now. (optional,
  already handled well)

### Verdict
APPROVED

### Review Confidence
Full read — plan/roadmap inputs, implementation notes, and the complete diff across all five
touched source files and three touched test files were read; the core memory-bound claim was
verified against the regression tests and the code's own control flow rather than taken on the
implementer's word; all four subproject checks (`ruff format --check`, `ruff check`, `mypy
--strict`, `fast-tests.sh`) were run and passed for both mission-interpreter and aircraft-layer.
