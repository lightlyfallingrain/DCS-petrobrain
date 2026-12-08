# miz-read-guards — implementation notes

Bug fix closing three backlog items that share one gap: reading members of an untrusted `.miz`
zip (a DCS World video-game add-on mission file). [[MI-B2]] (`RecursionError`/`TypeError` escaping
`read_miz` instead of `MizParseError`), [[MI-B5]] (no per-entry decompressed-size cap on `.miz`
zip-member reads, in mission-interpreter and aircraft-layer's collector), [[MI-B6]] (the same gap
plus a narrow `except` in `service/server.py`'s `_handle_get_brief_image`).

## The ZipExtFile finding (load-bearing for the whole fix)

[[MI-B5]]'s own filed wording proposed "before `archive.read(member)`, check
`archive.getinfo(member).file_size` against a small cap." Measured live, this check alone is
**not sufficient**:

- Built a real zip with one member whose real decompressed content was 200 MB (then 500 MB),
  then patched *only* the declared uncompressed-size field (both the local file header and the
  central directory record) down to 100 bytes, leaving the real compressed bytes on disk
  untouched.
- `archive.getinfo(name).file_size` reports the lie (100) — a pre-read check against it passes.
- `archive.read(name)` (an unbounded read, `n=-1`) **still decompressed the full 200–500 MB
  payload into memory** (`tracemalloc` peak tracked the real size, not the declared one) before
  raising `zipfile.BadZipFile: Bad CRC-32` on the resulting mismatch. CPython's `ZipExtFile.read()`
  with no size argument loops `while not self._eof: buf += self._read1(MAX_N)`, and `_eof` is only
  set once the decompressor itself reaches the real end of the stream (or `_left` runs out) — the
  loop does not stop early just because the header under-declared `_left`.
- Reading instead through `archive.open(name).read(cap + 1)` — an explicit, bounded size — stayed
  bounded: peak memory tracked `cap + 1`, not the real payload, against the identical lying-header
  file. This is because the bounded read passes `max_length=cap + 1` to the underlying zlib
  decompressor on every call, which caps that call's *output*, not just how much of the file is
  read.
- Net effect: a pre-read `file_size` check is a cheap, correct fast path for the common, *honest*
  case (an attacker who declares the bomb's real exploded size is rejected before any
  decompression happens at all) but does **not** by itself bound memory against a header that
  lies small. The actual bound comes from doing every member read through `ZipFile.open(name)`
  capped to `cap + 1` bytes, never through `ZipFile.read(name)`.

This is why `miz.reader.read_capped_zip_member` (mission-interpreter),
`collector.mission_file._read_capped_zip_member` (aircraft-layer), and `miz.mission_key._read_capped`
(test-only) all do the upfront `file_size` check *and* the capped `.open().read(cap + 1)` — not
either alone. Regression tests for the mechanism itself:
`mission-interpreter/tests/test_reader.py::test_read_capped_zip_member_bounds_memory_against_a_lying_header`
and `aircraft-layer/tests/test_mission_file.py::test_mission_key_from_bytes_bounds_memory_against_a_lying_header`.

## Cap values and where the numbers come from

Measured 2026-12-08 across five real sample missions: `mission-interpreter/research/samples/
Mission 02-Bagram.miz` (gitignored) and four more from `win-mac-sync/from-windows/mission-files/`
(gitignored, Windows-side DCS content, present only on this machine's checkout):

| file | `mission` (uncompressed) | `dictionary` | `mapResource` | largest briefing image |
|---|---|---|---|---|
| Mission 02-Bagram.miz | 346 KB | 30.7 KB | 5.7 KB | 2.0 MB (`Doc-2.png`) |
| M06.miz | **2.52 MB** | 26.3 KB | 3.7 KB | **5.0 MB** (`MES-PL-M6-1-1.png`) |
| M04.miz (flaming-aleppo) | 2.02 MB | 14.5 KB | 3.6 KB | 1.9 MB |
| Mi-8 Rescue Angels.miz | 1.34 MB | 12.2 KB | 1.7 KB | 0.69 MB |

The three Lua-table members (`mission`, `l10n/DEFAULT/dictionary`, `l10n/DEFAULT/mapResource`)
stay under 2.52 MB even on the largest sample; briefing images (PNGs) run far larger — up to 5.0 MB
— confirming the task brief's expectation that one cap would not fit both shapes well.

- **`MAX_LUA_MEMBER_BYTES` / `MAX_MIZ_MEMBER_BYTES` = 32 MB** — ~12.7x headroom over the largest
  measured Lua member (2.52 MB), for a much bigger mission than any sampled here.
- **`MAX_IMAGE_MEMBER_BYTES` = 64 MB** — ~12.8x headroom over the largest measured briefing image
  (5.0 MB).

Both are plain module constants (mission-interpreter is outside body-layer, so no tuning loader
exists there per root `CLAUDE.md`'s "Outside body-layer the loader does not exist").

## What changed, by file

- **`mission-interpreter/src/miz/reader.py`**
  - `MAX_LUA_MEMBER_BYTES`, `MAX_IMAGE_MEMBER_BYTES`, `_DECOMPRESSION_ERRORS` (mirrors
    aircraft-layer's own tuple, no shared import).
  - `read_capped_zip_member(archive, name, cap)` — the shared helper above, public so
    `service/server.py` can reuse it for the image route. `_read_capped_text_member` wraps it with
    a UTF-8 decode, converting `UnicodeDecodeError` to `MizParseError` too.
  - `_read_zip_members` now reads every member (`mission`, `dictionary`, `theatre`, `mapResource`)
    through the capped helper.
  - `read_miz` now catches `RecursionError` alongside `SyntaxError` at each of the three
    `loads(...)` calls ([[MI-B2]] Finding 2 — the vendored parser has no recursion-depth limit),
    and wraps the `resolve_dict_keys`/`_build_raw_mission` call in a `TypeError` catch ([[MI-B2]]
    Finding 3 — `_as_ordered_list`'s `sorted(value.keys())` on a mixed `str`/`int`-keyed table).
    Both re-raise as `MizParseError`.
- **`mission-interpreter/src/service/server.py`** — `_handle_get_brief_image` now calls
  `read_capped_zip_member(archive, member, MAX_IMAGE_MEMBER_BYTES)` instead of
  `archive.read(member)`; the `except` tuple is `(FileNotFoundError, zipfile.BadZipFile,
  MizParseError)` — `KeyError` (missing member) and every decompression-time exception are now
  folded into `MizParseError` by the helper, so the call site needs one new type, not several.
- **`mission-interpreter/src/miz/mission_key.py`** (test-only, [[MI-B5]]'s lowest-priority site) —
  `MAX_MIZ_MEMBER_BYTES` + `_read_capped`, same mechanism, raising plain `zipfile.BadZipFile`
  (this module defines no exception type of its own).
- **`aircraft-layer/src/collector/mission_file.py`** — `MAX_MIZ_MEMBER_BYTES`,
  `MizMemberTooLargeError` (a `zipfile.BadZipFile` subclass, deliberately — it needs no new entry
  in `_DECOMPRESSION_ERRORS` for `_mission_key_from_bytes_safe`'s existing never-raises fallback to
  already cover it), `_read_capped_zip_member`, used by `mission_key_from_bytes`.
- **`service/runs.py`'s `BAD_MISSION_FILE_EXCEPTIONS`** — unchanged. Every new failure shape
  (`RecursionError`, `TypeError`, an oversized/corrupt/unsupported-method member) now reaches it
  as `MizParseError`, already in the tuple — confirmed by `test_put_oversized_mission_member_is_
  400_bad_mission_file` and the existing non-finite-route-point test's sibling coverage.

## Tests added

- `mission-interpreter/tests/test_reader.py`: deeply-nested Lua table (RecursionError), mixed-key
  table (TypeError), honestly-oversized member (fast-path reject), lying-header member (the
  memory-bound regression test), unsupported compression method, corrupted member data — all via
  `read_miz`/`read_capped_zip_member` directly.
- `mission-interpreter/tests/test_service_server.py`: `PUT /missions/{key}` with an oversized
  `mission` member → `400 bad mission file`; `GET /brief/{key}/images/{n}.png` with an oversized
  or unsupported-compression-method image member → `404`, not a crash.
- `aircraft-layer/tests/test_mission_file.py`: honestly-oversized member, lying-header member
  (same memory-bound regression as above), unsupported compression method — all via
  `mission_key_from_bytes` directly.

## Verification

Each touched subproject's own checks, run from inside it:

- mission-interpreter: `ruff format --check`, `ruff check`, `mypy src` (strict), `pytest tests -q`
  — 322 passed, 5 skipped (the 5 are the usual gitignored-real-sample skips, unaffected).
- aircraft-layer: `ruff format --check`, `ruff check`, `mypy src` (strict), and
  `.claude/scripts/fast-tests.sh aircraft-layer` (smoke + targeted, `-m "not slow"`) — 46 passed.
  The full untargeted suite was not run to completion here: `tests/test_flight_control_law.py`'s
  `TestLv3RunawayToyPlant` simulation tests are slow (pre-existing, unrelated to this fix) and
  exceed a 100s window on their own; `fast-tests.sh`'s targeted selection (which includes every
  test file naming a changed module) is what this project's own commit/implementer convention
  runs for exactly this reason (root `CLAUDE.md`, "Tests: the fast set while working, the full
  suite once, at DoD").

## Open / for the next reader

- The cap values are a first cut with wide headroom, not a measured worst case — if a much larger
  real mission ever appears (e.g. a high-resolution 4K briefing map), the image cap in particular
  may need revisiting. The numbers and their source are recorded here specifically so that's a
  one-line change, not a re-investigation.
