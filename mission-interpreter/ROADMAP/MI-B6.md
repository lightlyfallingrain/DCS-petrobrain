# MI-B6 — `GET /brief/<key>/images/<n>.png` reads a zip member with no size cap and an incomplete exception catch

- [x] **MI-B6 — `service/server.py`'s `_handle_get_brief_image` calls `archive.read(member)` on a
  zip-member filename resolved from untrusted `.miz` content (`mission.pictureFileName<R|B|N>` ->
  `l10n/DEFAULT/mapResource`, read once at `PUT` time and stored in `images.json`), with no check
  of `ZipInfo.file_size` before decompressing, and a narrower exception catch than the entry
  deserves.** #status/done #needs-flight Filed 2026-12-08 from the mi-brief-prose security deep analysis
  (`plans/mi-brief-prose/security.md`), batch Stages 0-6 plus the comms fix.

  **Same gap as [[MI-B5]], a new site.** MI-B5 covers `archive.read(member)` for the `mission`/
  `l10n/DEFAULT/dictionary`/`l10n/DEFAULT/mapResource` entries in `miz/reader.py`'s
  `_read_zip_members` — a crafted entry's own `ZipInfo.file_size` is never checked against the
  compressed-on-wire cap (`MAX_MIZ_BODY_BYTES`) before decompressing, so a small compressed file can
  still expand to exhaust memory (ordinary deflate tops out around ~1032:1). This stage's new
  `_handle_get_brief_image` handler does the identical unguarded `archive.read(member)`, but on a
  **repeatable** path: the `.miz` is parsed once at `PUT /missions/{key}` time (filenames resolved
  and stored), then `GET /brief/<key>/images/<n>.png` re-opens the same stored `.miz` and
  decompresses the named member **on every call**, with no new upload needed. A crafted briefing-
  image entry sized as a decompression bomb costs the attacker one upload and the pilot/LAN peer
  that calls this route repeatedly (including the page's own `<img>` tag reload) pays the
  decompression cost each time.

  **Same gap as [[MI-B2]], a new site.** The handler's catch, `except (FileNotFoundError, KeyError,
  zipfile.BadZipFile)`, does not cover the decompression-time exceptions a corrupted/crafted zip
  entry can raise from inside `ZipFile.read()` — `zlib.error` (corrupted deflate stream),
  `RuntimeError` (an encrypted entry with no password set), `NotImplementedError` (an unsupported
  compression method). Any of these escapes as an unhandled exception from the request handler
  instead of the clean `404` every other malformed-input case on this path already produces. Not a
  process-killer (`ThreadingHTTPServer` gives each connection its own thread), but the one request
  gets a raw traceback/connection reset instead of a clean error.

  **Confirmed not a path-traversal or cross-file-disclosure issue**: `images[index]` only ever
  reaches `zipfile.ZipFile.read()` as an exact-match dict lookup against the already-open archive's
  own member-name table — `zipfile` does no path normalization on read, so a crafted `"../x"`-
  shaped filename either matches a literally-named member of the *same* `.miz` or raises `KeyError`
  (already caught); it cannot escape to the filesystem or another file. Worst case if the filename
  resolves to a real but non-image member is that member's bytes served back to the pilot's own
  browser with a hardcoded `Content-Type: image/png` — informational only, not filed separately
  (no sniffing-based exploit identified: the page's own renderer never executes fetched image
  bytes, and nothing else on the LAN is a trust boundary per project direction).

  **Fix**: before `archive.read(member)`, check `archive.getinfo(member).file_size` against a small
  cap (MI-B5's own fix, once applied, covers the shape to reuse) and treat an oversized entry the
  same as a missing one (`404`); widen the `except` tuple to also catch `zlib.error`, `RuntimeError`,
  `NotImplementedError` and respond `404`/`500` cleanly instead of letting them escape.

  Site: `mission-interpreter/src/service/server.py`'s `_handle_get_brief_image`.

  **Fixed on `fix/miz-read-guards`, merged to main 9f61b9b8 (2026-12-08).** `_handle_get_brief_image` now reuses `miz.reader.
  read_capped_zip_member` (capped to `MAX_IMAGE_MEMBER_BYTES`, its own wider cap -- real briefing
  images run several MB, larger than any Lua entry) in place of `archive.read(member)`; the
  `except` tuple is now `(FileNotFoundError, zipfile.BadZipFile, MizParseError)` -- narrower in
  element count than the plan's own "(FileNotFoundError, KeyError, zipfile.BadZipFile,
  NotImplementedError, RuntimeError, zlib.error)", but it covers the same set: a missing member, an
  oversized member, and every decompression-time failure are all folded into `MizParseError` by
  the shared helper now, so the call site needs only one additional type, not five.
  `plans/miz-read-guards/implementation.md` has the detail. Merged to `main` 2026-12-08, DoD PASSED
  (`plans/miz-read-guards/dod-check.md`). **`#needs-flight` kept**: see [[MI-B5]]'s own note -- one
  normal mission start that loads a brief-page image clears both tags.
