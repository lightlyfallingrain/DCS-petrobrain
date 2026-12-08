---
name: project-mi-brief-prose-security-2026-12-08
description: mi-brief-prose (Stages 0-6 + comms fix) security deep analysis -- the pattern "new LAN route re-exposes an old reader-site gap" generalized past MI-B5/MI-B2, plus what was checked and found clean (index.html XSS posture, verbatim-number check, key validation)
type: project
---

Full writeup: `plans/mi-brief-prose/security.md`. Verdict: APPROVED, one new backlog item
([[MI-B6]]) filed, not blocking.

**The generalizable lesson**: [[MI-B5]]/[[MI-B2]] were filed against `miz/reader.py`'s
`_read_zip_members`. This batch added a *second*, independent `archive.read(member)` call site
(`service/server.py`'s `_handle_get_brief_image`, serving `GET /brief/<key>/images/<n>.png`) that
has the exact same two gaps (no `ZipInfo.file_size` cap before decompressing, exception catch too
narrow for decompression-time failures) -- and this new site is *worse* than the one already
filed, because it is GET-repeatable against an already-stored `.miz` with no new upload required,
where the original sites fire once per `PUT`/mission-start. **When a feature adds a new
`archive.read(...)`/`zipfile.ZipFile(...)` call against the stored `.miz`, check it against
MI-B5/MI-B2's shape before assuming those two already cover the subproject** -- grep for
`archive.read(` and `zipfile.ZipFile(` across the whole diff, not just the file that originally
held the finding.

**Confirmed clean, worth not re-deriving**:
- `static/index.html`'s `el()` helper only ever uses `textContent` (never `innerHTML`) for any
  value carrying untrusted content -- mission-author briefing text, model-generated narrative
  prose, callsigns, place names, filenames (`alt`/`figcaption`) all go through `textContent` or
  `setAttribute`, which cannot execute markup. No XSS path despite the LLM's prose being
  structurally the kind of content prompt injection could try to corrupt.
- `synth/synthesize.py`'s `_verified_lines` (new this batch) drops any `comms`/`ndbs` line whose
  numbers don't appear verbatim in the exact prompt text sent to Ollama -- defense in depth against
  a hallucinated or injected frequency/channel reaching the pilot, on top of the schema's
  `epistemic_status` enum restriction and the system prompt's own instruction.
- `service/store.py`'s `is_valid_key` (64 lowercase hex, SHA-256 shape) gates every path-building
  method via `_key_dir`; no key-derived path traversal anywhere in this service.
- `service/server.py`'s `_serve_static` reuses `raster_chart_viewer`'s `relative_to`-based
  traversal guard -- not a new pattern, still correct.
- New geometry this batch added (`schema/briefing_facts.py`'s `FriendlyGround`/`WaypointTask`/
  `_mgrs_for`/`_nearest_own_waypoint_index`, `filter/relevance.py`) consistently uses
  `math.isfinite` before any distance/MGRS computation -- no new instance of the project's
  recurring unguarded-nonfinite-float category.
- `schema/pilot_brief_page.py`'s `_comms`'s `float(token)` on a regex match from model-authored
  text can overflow to `inf` on a pathological input, but the only consumer
  (`radio_presets.channels_for_frequency`) just fails the `==` comparison harmlessly -- no crash,
  no issue.

See [[project_bl15_stage2_network_exposure_raises_prior_low_findings]] for the sibling lesson this
one extends (a parser's severity rises when a plan gives it a network entrypoint); this one is the
same shape one level down (a *site*, not just a severity rating, needs re-checking per new route).
