## Security Deep Analysis: MI-10 (kneeboard sync, brief-page side)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Batch: MI-10 (plan Stage 5) · `4a2b541d..9fb22581` on `feature/mi10-kneeboard-sync`.

**Self-review.** Mode 2 performed by the main loop on code it wrote (non-agentic session).
Mitigation: read from `git diff main..HEAD`, walked Mode 2 step 4 item by item, and ran each
hostile-input claim below instead of reasoning it.

Threat model (role file): LAN-only, single user; a LAN peer writing valid-looking edits is not a
finding (user, 2026-11-28). In scope: injection, paths, unbounded/malformed input that crashes or
wedges a listener or poll loop, exhaustion, script injection into the page.

### Dependency Status
No dependency change (stdlib only server-side; `edit-sync.js` is plain script, no package).

### Code Findings

| File:Line / area | Pattern | Assessment | Action Required |
|---|---|---|---|
| `store.py` `_key_dir` / `_EDIT_FILES` | file path from URL | Key must match 64 hex before it names a directory; file names are constants; the section id is a JSON map key, never a path (`fullmatch`, `^[a-z][a-z0-9_-]{0,31}$`). Tests cover `../x`, `a/b`, trailing newline. | none |
| `server.py` `_read_json_body` | request body | `Content-Length` missing/negative/non-int/over cap → 400 (64 KiB section, 256 KiB nav); over-cap bodies ≤ 1 MiB drained first. Test: over-cap → 400, not reset. | none |
| `server.py` `_finite_float`, `_reject_json_constants` | non-finite floats via `json.loads` | `NaN`, `Infinity`, `-Infinity` and overflow (`1e999`) all 400 at parse; nothing stored. Tests for each. | none |
| `server.py` `_since_from` | `int()` on query | Only `[0-9]{1,18}` reaches `int()`; `-1`, `abc` → 400 (tests). | none |
| `server.py` nav shape | list lengths | `rows` ≤ 500, `recomputed` ≤ 501, top level only (A5); the stored nav document is never handed to world-model by the service (the page calls `nav-recompute`, which keeps its own [[MI-B9]] cap). | none |
| `store.py` `EditsFileError` | corrupt stored file | 500 with the file's name and reason, file left untouched; the handler thread survives (test). The message names the file and key only, no host path. | none |
| `index.html` rendering of edits | stored script injection | Every edited value reaches the DOM through `el(..., {text})` → `textContent`, `input.value`, or `setAttribute` with code-chosen attribute names; the only `innerHTML` uses assign `""`. A LAN peer writing `<script>` into a section gets literal text. | none |
| deeply nested JSON in a stored value | parser recursion | Measured: `json.loads` of 100 000 nested arrays parses on this venv's Python 3.14, and Node parses 30 000 (the most a 64 KiB section can hold) and stringifies 5 000. Not a crash path on either side. iPad Safari's limit not measured. | none — **not filed, intentionally**: no failure demonstrated, and the worst case is that page's sync erroring until the file is reset |
| no socket read timeout (all MI routes) | stalled client holds a thread | **Pre-existing**, not made reachable by this feature (every MI route already reads bodies this way). Same class as [[RC-B9]], reproduced there. | **Filed [[MI-B11]]**; not blocking |
| writes accepted for any well-formed key | disk use | A LAN peer can create `brief-edits.json` / `nav-edits.json` under any 64-hex key: ≤ 64 × 64 KiB + 256 KiB ≈ 4.3 MB per key, with no limit on keys. **Pre-existing at a larger scale**: `PUT /missions/{key}` already stores up to 100 MB per arbitrary key. | Low risk — **decision for the user**, below |

**Finding (low risk):** MI-10's edit routes accept a write for a mission key the service has never
seen.
**Location:** `server.py` `_handle_write_edits`.
**Probability:** low — needs a hostile LAN machine that targets this port deliberately.
**Impact:** low — disk use, about 4.3 MB per invented key, on top of the existing 100 MB/key path.
**Recommended action:** (C) — refuse a write (404) unless the key has a stored mission
(`store.has_route(key)`). The brief page only exists for such a key, so nothing legitimate is
lost; about 3 lines plus a test. It does not close the larger `PUT /missions/{key}` path, which is
by design (the collector uploads unknown missions).

Options:
  (A) Ignore — document acceptance of this risk
  (B) Add to backlog — fix in a future session
  (C) Fix now — Implementer → Reviewer of the fix, inside this segment
  (D) Stop — do not proceed until resolved

### Verdict
APPROVED — no confirmed or probable vulnerability in the feature diff. One low-risk item awaits
the user's choice (A-D); one pre-existing item filed as [[MI-B11]].

### Required Fixes
None.

### Re-check after the fix (user choice "C", 2026-12-15)

The low-risk finding is closed: a write under a key with no stored mission is `404` and creates
nothing (test, 4 cases, shown red without the check). What remains is the pre-existing
`PUT /missions/{key}` path (by design) and [[MI-B11]]. Verdict unchanged: **APPROVED**, now with no
open item.
