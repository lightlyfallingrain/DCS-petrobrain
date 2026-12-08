## Security Deep Analysis: mi-brief-prose

**Batch:** Stages 0-6 plus the comms fix, `a4b98dab..12a6c162` (mission-interpreter, body-layer,
world-model).

### Dependency Status

No dependency change. Stdlib only (`http.server`, `zipfile`, `re`, `json`), plus the existing
vendored `_vendor/dcs_lua` and the project's own `WorldModelClient`/`OllamaClient` HTTP seams.

### Scope

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; nothing here controls
real hardware. Threat model per project direction: single-user, LAN-only; a LAN peer sending
Petrobrain a command or a well-formed-but-false value is not a threat — only OWASP-style
injection/parsing/resource-exhaustion issues count. The new surface this batch adds is the MI
service's `GET /brief/current`, `GET /brief/<key>/images/<n>.png`, and static file serving
(`static/index.html`), plus the model-output path feeding that page's `comms`/`ndbs` sections.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `service/server.py:266-290` (`_handle_get_brief_image`) | `archive.read(member)` on a zip member resolved from untrusted `.miz` content (mission-author `mapResource` filenames), no `ZipInfo.file_size` cap before decompressing | Same decompression-bomb shape already filed as [[MI-B5]] against `miz/reader.py` — new site, and *repeatable via GET* with no new upload needed (the stored `.miz` is re-read on every call, including the page's own `<img>` tag reload) | Filed as [[MI-B6]], not blocking |
| `service/server.py:278-285` | `except (FileNotFoundError, KeyError, zipfile.BadZipFile)` doesn't cover `zlib.error`/`RuntimeError`(encrypted entry)/`NotImplementedError`(unsupported compression) from a corrupted/crafted member | Same shape already filed as [[MI-B2]] against `miz/reader.py` — new site; not a process-killer (`ThreadingHTTPServer` isolates the request to its own thread), just an unclean error instead of `404` | Filed as [[MI-B6]] (bundled with the row above, same fix site), not blocking |
| `service/server.py:266-290` | Content-Type hardcoded `image/png` regardless of what the resolved member actually is | If `images[index]` happens to resolve to a real but non-image zip member, its bytes get served with a wrong Content-Type to the pilot's own browser | Informational only — no traversal possible (`zipfile.read` does a dict lookup within the already-open archive, never touches the filesystem, and can't escape to another file); `static/index.html` never executes fetched bytes as anything but an `<img>`. Not filed. |
| `service/server.py:152-157`, `_BRIEF_IMAGE_RE` | `int(image_match["index"])` runs before `_handle_get_brief_image`'s own validation, on a regex-matched digit string of unbounded length | A very long digit string could in principle hit Python's int-string-digit-limit `ValueError` (CPython 3.11+ default, ~4300 digits) uncaught | Informational only — bounded by the HTTP request-line itself, affects only the one request's thread, no server-wide effect. Not filed. |
| `static/index.html`'s `el()`/`renderImages`/`renderComms`/etc. | Every value that can carry mission-author or model-generated text goes through `node.textContent =` or `setAttribute` | Confirmed clean — no `innerHTML` assignment with untrusted content anywhere; this closes off the most obvious prompt-injection-to-XSS path (a hijacked model's prose, or an author's briefing text, cannot execute as markup) | None |
| `synth/synthesize.py`'s `_verified_lines`/`_numbers_in` (new this batch) | Drops any `comms`/`ndbs` line whose numbers don't appear verbatim (by float value) in the exact text sent to Ollama | Confirmed effective defense-in-depth against a hallucinated or injected frequency/channel reaching the pilot, on top of the schema's `epistemic_status` enum restriction | None |
| `schema/pilot_brief_page.py:112-115` (`_comms`) | `float(token)` on a regex match pulled from model-authored text; Python's `float()` silently returns `inf` on overflow rather than raising | The only consumer, `radio_presets.channels_for_frequency`, just fails the `==` comparison harmlessly on `inf`/`nan` — no crash | None |
| `schema/briefing_facts.py` new geometry (`FriendlyGround`, `WaypointTask`, `_mgrs_for`, `_nearest_own_waypoint_index`), `filter/relevance.py` | New distance/MGRS computations over `.miz`-derived x/y | All guarded with `math.isfinite` before use, consistent with this project's established "sane values, always" pattern — no new instance of the recurring unguarded-nonfinite-float category | None |
| `service/store.py`'s `is_valid_key`/`_key_dir` | Every path-building method validates the key (64 lowercase hex) before it can name a directory | Confirmed clean, no change this batch — re-verified because the batch adds new readers (`load_images`) over the same gate | None |
| `service/server.py`'s `_serve_static` | `relative_to`-based traversal guard, same pattern `raster_chart_viewer` already established | Confirmed clean, not a new pattern | None |
| `prompts.py`'s coordinate-leak boundary | Unchanged this batch; re-checked because `comms`/`ndbs` are new model-output sections | Still holds — the user message built by `_build_user_text` carries no raw coordinate, group name, or bullseye; the new sections don't add a new data source to the prompt | None |

### Known, pre-existing, unaffected by this batch

- [[MI-B2]] (`RecursionError`/`TypeError` escaping `miz/reader.py`'s parse) and [[MI-B5]]
  (decompression-bomb on `_read_zip_members`) remain open; this batch doesn't touch their fix
  sites.
- The earlier terminal-escape finding (console output) is known and left to the user, per the
  task brief — not re-litigated here.

### Verdict

**APPROVED**

### Required Fixes (if any)

None blocking. [[MI-B6]] filed to `mission-interpreter/ROADMAP/MI-B6.md` (and indexed in
`mission-interpreter/ROADMAP/mission-interpreter-roadmap.md`) for the two low-severity, non-blocking
findings at the new `GET /brief/<key>/images/<n>.png` site.
