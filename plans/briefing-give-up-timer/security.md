## Security Deep Analysis: briefing-give-up-timer

Batch: all four reviewed stages (`ea3c414c` fix, `c17e61ee` re-review fixes, `bce7011a` fix,
`c17e61ee..57f7d0f7` live-testing fixes), commit range `0da822ea..80b34c60`. Verified against an
isolated `git archive 80b34c60` snapshot (the branch tip was checked out in the feature worktree
`/Users/sg/Code/DCS-petrobrain-briefing-timer`); `git diff 0da822ea..80b34c60` read in full.
Petrobrain is a DCS World video-game add-on; nothing here controls real hardware. Single-user,
LAN-only threat model: a LAN peer sending Petrobrain a command or a well-formed-but-false value is
not a threat (user direction). In scope here: code execution, computer access, what a port scanner
reaches, LLM prompt injection, dependency/framework risk, secrets — not player-facing correctness
(that is Reviewer's remit, and this batch's review.md already covers it in depth).

### Dependency Status

No new dependency. `world-model/src/coordinates/mgrs.py` uses `pyproj`, already declared in
`world-model/pyproject.toml` (`pyproj>=3.6`) for this subproject's existing coordinate work.
`tools/generate_weapon_names.py` and `mission-interpreter/src/miz/weapon_names.py` read a pydcs
release as *data* (never import or execute pydcs) — no new runtime or install-time dependency
either.

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `mission-interpreter/tools/generate_weapon_names.py` (whole file) | Dev-time generator writes Python source using `{value!r}` (`repr()`) for both dict key and value | **False positive for code injection.** `repr()` is the standard safe way to embed an arbitrary string as a Python string literal — it escapes quotes, backslashes and control characters, so no crafted `name`/`clsid` string from the pydcs source can break out of the literal and inject a second statement. The regex that extracts `clsid`/`name` (`_WEAPON_LINE`) only ever feeds `repr()`, never `eval`/`exec`/`format()`-into-code. Separately, this tool is never run against network or mission data — it is a one-off developer command against a manually downloaded pydcs release, not reachable from any Petrobrain process or the LAN. | None. |
| `mission-interpreter/src/schema/territory.py::_nearest_label`, `candidate_legend_colours` | Untrusted `.miz` `TextBox.text` (mission-author-controlled) flows, unmodified, into `LegendColourCandidate.nearest_label`, then into the legend question's text (`player_intent/questions.py::_detect_legend_questions`) shown to the player and logged | Checked for LLM prompt injection: `detect_questions` is a pure function (no model call in this path); the question text is only ever shown to the human player on the local console and read back as `PlayerAnswer.parsed` — it is the *player's own typed answer* that becomes mission understanding, not the TextBox string itself, which is not carried forward into `Territory`/`FilledArea` (only `fill_color`/`legend`-from-answer are). So no path from an attacker-controlled label to anything the model reads as instructions, and no path to a shell/file/query. Confirmed by reading `join_legend_answers` and every consumer. | None — false positive for prompt injection, by construction (the untrusted string is terminal only, never re-ingested). |
| `mission-interpreter/src/player_intent/questions.py::_detect_legend_questions`, `main.py::interpret` logging (`_stage`) | Untrusted mission strings (TextBox labels, mission filename via `Path(miz_path).name`) reach `logger.info`/console `output.write` as plain text, no control-character stripping | Pre-existing pattern, not introduced by this diff — `player_intent/console.py` (unchanged here) already prints `Question.text` to a `TextIO`, and this feature only adds two new sources of text that flow through the same unchanged sink (a label string, and the colour word / MGRS string it already validates to a fixed character set). A hostile `.miz` could in principle embed ANSI/terminal escape sequences in a `TextBox.text` or drawing/mission name that reach a real terminal via this console output — classic terminal-escape-injection, OWASP-style. This is a widening of what untrusted data reaches an existing, unguarded sink, not a new sink, and the realistic payload is a downloaded `.miz` mission file (same trust boundary as the whole MI pipeline already assumes — DCS missions are treated as untrusted input project-wide, per `filter.crew_available`'s whole premise). | Low-risk finding, presented below for a decision rather than blocked on. |
| `mission-interpreter/src/schema/territory.py::_finite_float`, `_alpha_byte`, `_polygon_outline`, `_rect_corners` | New untrusted-`.miz`-drawing parse path (`mapX`/`mapY`/`width`/`height`/`angle`/`points[*].x,y`/`fillColorString`) | Correctly guarded: every float is run through `_finite_float` (explicit `isfinite` + bool-exclusion, mirroring `miz/reader.py`'s own helper per this project's "Sane values, always" rule) before being used in `_rect_corners`'s trig or `_centroid`'s arithmetic; a missing/non-finite required field drops the whole shape (`None`) rather than emitting a broken outline. `fillColorString` is only ever parsed as a fixed-length hex string (`_alpha_byte`), with `ValueError` caught. No path to `int()`/`math.floor` on an unchecked `float`. This is exactly the NaN/Infinity-at-a-wire-boundary pattern this role's own memory (`project_nan_infinity_int_conversion_at_lan_boundary.md`) flags elsewhere, and here it is done right. | None — checked, correct. |
| `mission-interpreter/src/schema/briefing_facts.py::_build_loadout`, `_station` | New untrusted-`.miz` payload parse path (pylon table keys, `num` field) used as a station number | `_station` excludes `bool` (an `int` subclass), checks `math.isfinite` and integer-valued-ness before `int()`, returning `None` otherwise — matches the same "`isfinite` before `int()`" rule from the memory note above, applied correctly at a second new site in this diff. Sort key `str(item[0]).zfill(8)` degrades to a string sort on a non-numeric key rather than raising. | None — checked, correct. |
| `world-model/src/coordinates/mgrs.py::wgs84_to_mgrs`, `world-model/src/query/describe.py::_mgrs_or_none` | New coordinate transform fed `lat`/`lon` derived from DCS `(x, z)` | `wgs84_to_mgrs` itself re-checks `math.isfinite` and the UTM/MGRS lat/lon range before doing any arithmetic, raising `ValueError` on either failure; `_mgrs_or_none` catches exactly that and returns `None` rather than propagating or crashing the `describe_position` call. The upstream `x`/`z` this traces back to (mission unit positions, drawing centroids) are already finite-checked before this point in the pipeline (pre-existing `miz/reader.py`/`schema/territory.py::_finite_float`). No unguarded `int()`/comparison on a value that could carry `NaN`/`Infinity` through this new code. | None — checked, correct. |
| `mission-interpreter/src/world_enrich/enrich.py::_enrich_group` | New HTTP call shape: `client.get_describe_position(first_unit.x, first_unit.y)` with no name search | Removes a `find_place_by_name` call on group names, not a security-relevant change — the position is still only ever an already-finite float, no new injection surface. Correctness of *why* this changed is the Reviewer's remit (already covered in review.md). | None. |
| `mission-interpreter/src/service/store.py::ReadingStore._stale_warned` | New unbounded-for-process-lifetime `set[str]` keyed by mission key | Already assessed in `review.md` as an acceptable, bounded-in-practice memory growth (one entry per distinct pre-upgrade mission key ever seen, cleared by a service restart) — concur. Not an attacker-controlled growth vector: keys come from `is_valid_key`-validated, locally-generated mission identifiers, not arbitrary network input; a LAN peer cannot pump this set by sending requests (per the "LAN commands are not a threat" rule, and in any case there is no endpoint here that takes an arbitrary string into this set without going through the existing key-validation path). | None — checked, false positive for resource exhaustion from this threat model. |
| `mission-interpreter/src/service/runs.py` (`_stage`/`logger.info` additions) | New progress-logging lines, including `key[:12]` | Truncated mission-run key, not a secret (a locally-generated content hash per `review.md`'s own description of the mechanism); no credential or token logged anywhere in this diff (grepped the full diff for `secret`/`password`/`token`/`api_key`: no hits). | None. |

### LLM Prompt Injection — specific check

The one new path where untrusted `.miz` text could reach a model is the legend-question flow
traced above, and it does not: `detect_questions`/`_detect_legend_questions` build question text
for the human console only, and the model-facing pipeline (`synth.synthesize_mission_understanding`,
called earlier in `interpret()` against `raw.briefing`) is unchanged by this diff — this feature
adds no new text into that call. The `_stage` progress-logging context manager and the
`ownship_unit_type`/radio-numbering/weapon-name additions are all display-only, never reach
`OllamaClient`.

### Verdict

**APPROVED** — no exploitable vulnerability, no code-execution path, no new dependency risk, no
secret exposure, no LLM prompt-injection path introduced by this batch. One low-risk finding
(terminal-escape injection via untrusted mission text reaching an existing, pre-existing console
sink, now fed by two new sources) is presented below rather than blocking, since it widens an
existing unguarded sink rather than creating a new one, and the sink itself is pre-existing code
not touched by this branch.

### Low-risk finding (not blocking)

**Finding:** A hostile `.miz` mission's drawing `TextBox.text` (the nearest-label string used in a
legend question) or its filename could contain terminal control/escape sequences that `player_intent/
console.py`'s `output.write()` (a real terminal in normal use) renders uninterpreted — cursor
moves, colour changes, title-bar changes, or (depending on terminal and version) more.
**Location:** `mission-interpreter/src/player_intent/questions.py::_detect_legend_questions` (new
source of untrusted text) feeding the pre-existing, unchanged `player_intent/console.py` sink.
**Probability:** low — requires a `.miz` from an untrusted source (e.g. downloaded from a mission
sharing site) with a crafted `TextBox` label, and DCS missions are already the project's accepted
untrusted-input boundary.
**Impact:** low — best case for an attacker is a confusing terminal display; this is a local
single-user console, not a shared or remotely-viewed terminal, and no code execution or file access
follows from a terminal escape sequence in a modern terminal emulator in default configuration.
**Recommended action:** no change needed now; if this project later prints mission-author text to
a more sensitive sink (a log file collected elsewhere, a TTS pipeline that could misinterpret
control characters, or any session a second person might watch over), strip or escape control
characters before printing.

Options:
  (A) Ignore — document acceptance of this risk
  (B) Add to todo.md — fix in a future session
  (C) Fix now — I'll address it before continuing
  (D) Stop — do not proceed until this is resolved

Not filed as a backlog item, intentionally: this is below the bar for a tracked item on this
project's own terms (single-user LAN console, pre-existing sink, best case is a garbled local
terminal) — recorded here for the user's decision (A/B/C/D above) rather than minted as an ID. If
the user picks (B), it should get a `MI-B<n>` at that point.

### Licensing note (passed through from review.md, not this role's remit)

`review.md` (the `c17e61ee..57f7d0f7` pass) flags that `mission-interpreter/src/miz/weapon_names.py`
is pydcs-derived (LGPL-3.0) data generated into this repo without the license file `_vendor/
dcs_lua` ships alongside its own LGPL-3.0 vendoring, against this project's stated "no GPL deps" /
CC BY-NC-SA 4.0 public posture. This is a licensing judgment call, not a security defect — noting
it here only so it is not lost between review passes, with no verdict from this role.

### Passed to Reviewer

None — the one player-facing/correctness-adjacent item in this batch (the `84.0°N` MGRS band-letter
boundary curiosity) was already caught and dispositioned by Reviewer in `review.md` as an optional,
non-blocking note; nothing new of that kind surfaced in this pass.
