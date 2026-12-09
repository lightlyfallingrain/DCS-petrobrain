### Review Summary

Round 5 of `feature/mi-brief-comms-format` (mission-interpreter), reviewed at tip `e5bcda67`
(merged into this worktree via `git merge --ff-only`, clean tree, HEAD was a strict ancestor).
Scope: `git diff a8413034..e5bcda67 -- mission-interpreter`, excluding `edd0a302` (`--rebuild`
flag, confirmed out of scope — touches only `service/__main__.py`, `service/runs.py`,
`service/server.py`, `service/store.py`, none of which overlap the in-scope files).

In-scope changes, checked against the user's own words in
`docs/acceptance/2026-12-08-brief-comms-feedback.md` (2026-12-09 sections):

1. `static/index.html` — tables back to auto layout (confirmed the regression: `table-layout:
   fixed` takes a numeric column's `width: 1%` literally, so unwrapped `nowrap` content spills
   over its neighbour — matches "columns overlap in nav plan"). `renderNavaids` replaces
   `renderList`, same `el(..., {text: ...})` pattern as every other table (confirmed `textContent`,
   never `innerHTML`, at `el()`'s definition, line 95). `renderList` is gone and nothing else calls
   it (grepped).
2. `weapon_short_names.py` — `_MISSILE_POD_RE`'s role-tag group now also accepts end-of-string.
   Verified directly: `"9S846 Strelets - 2 x 9M39 Igla"` matches and yields `"2 x 9M39 Igla"`;
   `KMGU-2`/`B-8V20A` (dispenser/rocket-pod shapes, which continue past the designation) still
   correctly return no match. No catastrophic-backtracking shape (no nested unbounded groups
   against the same character class) — probed with adversarial 200+ char inputs, sub-millisecond.
3. `pilot_brief_page.py` — `_COMMS_FREQ_COLON_RE` splits "<freq> MHz: purpose" into two segments
   before classification; `_MODEL_RADIO_PAREN_RE` strips the model's own radio parenthetical once
   code resolved a channel (closed, escaped `ZERO_BASED_RADIOS` set, no injection risk); the
   leading band-word drop from `name` when `radio_channel` is non-empty; the two guards removed
   (`not candidates`, `not purpose and not extra_name_parts`) now let a bare `"<name> - <freq>
   MHz"` line split with an empty purpose instead of falling back — verified directly against the
   real CSAR mission's own "Wingman - 119.700 MHz" line (previously fell back per
   `implementation.md`'s round-4 replay; now splits to `{'name': 'Wingman', 'radio_channel':
   'R-863 ch0, ch9', 'purpose': '', 'frequency': '119.700 MHz'}`); `_navaid_item` splits a navaid
   line into name/frequency/mgrs.

Checks run (from inside `mission-interpreter/`, main checkout's `.venv`): `ruff format --check`
clean, `ruff check` clean, `mypy --strict src` clean, full suite `388 passed, 5 skipped`.

Per "verify by mutation, per entry": replayed `build_pilot_brief_json` directly against the real
stored missions, not just the implementer's own quoted replay output — including the mission the
feedback names (`861952c3cc41...`) as it exists **now** on disk, not the screenshot text quoted in
the feedback doc (the model's own phrasing is non-deterministic across reruns, so the two differ).
That replay is where the one required fix below came from.

### Required Fixes

1. **`_navaid_item`'s trailing-separator strip misses the em dash DCS/Ollama actually writes, so a
   dangling "—" survives into the pilot-facing Name column.** `name.strip(" -–:,")` (line 417)
   strips ASCII hyphen and **en** dash (U+2013, "–") but the stored reading named in the feedback
   doc (`861952c3cc41...`, as it exists on disk today) writes **em** dash (U+2014, "—") before the
   frequency: `"NDB Al Hanadi — 414 kHz"`. Reproduced directly against that stored
   `understanding.json`: every one of its six navaid rows renders with a trailing em dash, e.g.
   `{"name": "NDB Al Hanadi —", "frequency": "414 kHz", "mgrs": None}`. This is new code in this
   diff (`_navaid_item` is net-new), not a pre-existing gap being carried forward, and it is
   directly player-visible (every navaid name in that mission gets a trailing dash). Fix: include
   the em dash in the strip set (and consider whether `_COMMS_SEGMENT_SEP_RE`, line 72, which
   already handles " - " / " – " but not " — ", has the same gap on the comms side of the same
   mission — that regex is pre-existing, not part of this diff, but the same stored reading's comms
   lines use commas + em dash as separators and still fall back to the full-text fallback path for
   that reason; worth a decision on whether that's accepted fallback behaviour or a follow-up item,
   not a blocker for this round).

### Optional Refinements

- No `implementation.md` entry exists for this round's three in-scope commits (`dd0731a4`
  auto-layout fix, `b38aa1f4` missile-pod regex, `e5bcda67` navaids/colon-split) — the file's last
  section is "Round 4 follow-up." Every prior round left a dated section with its own replay output
  and check results; this one didn't, which is the only reason the "Wingman" line's actual fix had
  to be confirmed by direct replay here rather than by reading a stated result. Not a blocker — the
  commit messages and the diff were sufficient to review — but worth asking whoever runs the next
  round to keep the convention, since it's what made round 4's required-fix verification cheap.
- The two guard removals in `_split_comms_line` (`not candidates`, `not purpose and not
  extra_name_parts`) have no dedicated unit test for the bare 2-segment case — only indirect
  coverage via the full real-mission replay. Both are now confirmed correct by direct probing
  (`_comms_item` on `"Wingman - 119.700 MHz R-863 CHANNEL 9"` and the bare form), but a small unit
  test pinning `_split_comms_line("Wingman - 119.700 MHz", {}, None)` would catch a future
  regression faster than relying on a stored-mission replay to notice (optional).

### Verdict

NEEDS REVISION — one required fix (the em-dash strip gap in `_navaid_item`), otherwise clean:
scope matches the user's words, regex changes are safe and correctly scoped, textContent is used
throughout, type checks and the full suite pass.

### Review Confidence

Full read of the in-scope diff (`static/index.html`, `weapon_short_names.py`,
`pilot_brief_page.py`, and their test files). Mutation/replay performed directly against the real
CSAR mission (confirms the Wingman fix) and the real mission named in the feedback doc as it exists
on disk today (surfaced the em-dash defect). Did not re-verify the excluded `--rebuild` commit
beyond confirming its file list doesn't overlap this diff's files.
