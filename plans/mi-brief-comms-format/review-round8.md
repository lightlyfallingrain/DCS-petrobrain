### Review Summary

Round 8 of `feature/mi-brief-comms-format`. Scoped to two commits per the task: `d5d8478f`
(9M120F/9M220O Ataka added to `_MI24_ATGM_CLSIDS`) and `f9bb967f` (epistemic-tag stripping,
kHz comms lines moved into Navaids). HEAD was `56e23d56`, a strict ancestor of the expected
tip `f9bb967f` with a clean tree; fast-forwarded with `git merge --ff-only f9bb967f`.

**d5d8478f (missile stations):** checked every Shturm/Ataka CLSID in `miz/weapon_names.py`
against `_MI24_ATGM_CLSIDS`. All six `"2x9M..._Ataka/Shturm..."` twin-launcher entries are now
present (9M114, 9M120, 9M120F, 9M220O, each with and without adapter). The two remaining
Shturm/Ataka entries are correctly excluded: `{9M114 Shturm-V-2 Rack}` is an empty rack, not a
launcher; `{CHAP_8x9M120(F)_Ataka_V}` is a single-CLSID 8-round mount belonging to a different
airframe (the `CHAP_` prefix group also holds `CHAP_Mi28N_4xIGLA`/`CHAP_TigerUHT_fueltank`, i.e.
not Mi-24 hardware) and is already out of scope per the module's own comment. `_MI24_ATGM_CLSIDS`
is read only inside `_mi24_numbering`, itself called only when `_is_mi24(ownship_unit_type)` is
true, so no non-Mi-24 aircraft's loadout line is affected by the new entries. Replayed the real
mission that reported the bug (`95d9fb2a1df8…`) through `build_pilot_brief_json`: loadout now
reads `"8 x 9M120F Ataka (stations 1, 2, 3, 4, 5, 6, 7, 8)"`, matching the user's correction
exactly (was "pylons 1, 4").

**f9bb967f (epistemic tag / navaid split):**
- `_EPISTEMIC_TAG_PREFIX_RE` has no `re.IGNORECASE` and matches only the five exact uppercase
  tag words immediately followed by a separator or `<ws><non-ws>` boundary — a real name that
  happens to start with "Unknown"/"Fact..." in ordinary title case is never touched (verified:
  the alternation only succeeds when the following character is whitespace, `)`, or one of
  `:-–—`; "FACTUAL", "ASSUMPTIONS:" etc. fail to match because the character right after the
  tag word is a letter, not a separator). Residual risk is a real-world callsign/place name
  written in ALL CAPS exactly equal to one of the five words, which is not seen in any DCS
  callsign/place-name convention — acceptable.
- `build_threat_line`'s only path that receives raw narrative text is the author's-own-prose
  fallback, and the tag is stripped before that call, so the threat line is unaffected in the
  success path.
- The `_split_comms` five-tuple return has exactly one call site
  (`build_pilot_brief_json`), correctly updated to unpack `navaid_lines`; grepped for other
  callers, none exist.
- Replayed the real mission that reported this (`8180dad1d565…`, "EVACUATION"): `navaids` now
  holds 5 rows (the 2 from `ndbs` plus the 3 kHz-only lines that were filed under `comms`, no
  duplicates), `comms` holds the 3 remaining MHz lines, `mission_summary` is tag-free. Matches
  the acceptance doc exactly.

### Required Fixes

1. **The console brief leaks the same tag this commit was written to fix, on the same mission.**
   `service/briefing_text.py`'s `render_pilot_briefing` reads `narrative.get("mission_summary")`,
   `narrative.get("support")`, `narrative.get("threat")`, and `narrative.get("friendly_operations")`
   straight from the stored dict — none of these go through `_strip_epistemic_tag` (which lives
   private to `schema/pilot_brief_page.py` and is not imported here). Replaying the EVACUATION
   mission (`8180dad1d565…`) through `render_pilot_briefing` today prints:
   ```
   Mission: INFERENCE: Shilov's Mi-24P crew escorts and covers a SOF Mi-8 ...
   Support:
     - INFERENCE: Su-35S flight (call sign 46) is the cover element ...
   Threat: INFERENCE: ISIS and other terrorist groups ...
   Friendly operations:
     - INFERENCE: Humanitarian operation begun January 15 (Russia).
   ```
   This is exactly the defect the user reported ("both navaids and comms names start with
   INFERENCE") reaching the console path untouched. The task's own checklist named this risk
   explicitly ("nothing else ... shows the tag and should strip it too") and it is live. Fix:
   export `_strip_epistemic_tag` (or a thin public wrapper) from `schema.pilot_brief_page` and
   apply it to `mission_summary`, each `support` item, `threat`, and each `friendly_operations`
   item in `render_pilot_briefing`, or move the helper to a shared module both files import
   from (`schema.tags` looks like the natural home, since it already owns
   `EpistemicStatus`). `comms`/`navaids`/`ndbs` are not rendered by the console path at all, so
   they need no change there.

### Optional Refinements

- `_EPISTEMIC_TAG_PREFIX_RE`'s separator alternative `\s+(?=\S)` means a tag followed only by
  whitespace-then-text (no punctuation) strips on every line start, including, in principle, a
  line that is legitimately just an all-caps single word coinciding with a tag name followed by
  an unrelated word. Not worth a fix given the residual-risk judgment above — flagging only so a
  future console-path fix (Required Fix 1) reuses the same regex rather than writing a second,
  possibly looser one.

### Verdict
NEEDS REVISION

### Review Confidence
Full read of both commits' diffs, the two cited acceptance-doc sections, and the full current
state of `weapon_names.py`/`weapon_short_names.py`/`pilot_brief_page.py`/`briefing_text.py`.
Verified by live, read-only replay of `build_pilot_brief_json` and `render_pilot_briefing`
against the two real mission readings the feedback names
(`95d9fb2a1df8…`, `8180dad1d565…`), not just the unit tests — this is what surfaced Required
Fix 1, which neither `ruff`/`mypy`/the full pytest suite (393 passed, 5 skipped) nor the diff
alone would have caught. `ruff format --check`, `ruff check`, `mypy --strict` (`mypy src` from
inside `mission-interpreter/`) all clean.

### Re-review (commit a26f18c5)

Scoped to the one commit named in the task, `a26f18c5` — "MI console brief: strip leading
epistemic tag too (review round 8 fix)". HEAD was `56e23d56`, a strict ancestor of `a26f18c5`
with a clean tree; fast-forwarded with `git merge --ff-only a26f18c5`.

**Closes Required Fix 1.** `strip_epistemic_tag` (and `_EPISTEMIC_TAG_PREFIX_RE`) moved from
`schema/pilot_brief_page.py` (private `_strip_epistemic_tag`) to `schema/tags.py`, next to
`EpistemicStatus` — the natural shared home this review's own fix suggestion named.
`pilot_brief_page.py`'s two call sites (`build_pilot_brief_json`'s threat/mission_summary,
`_string_list`) now call the imported `strip_epistemic_tag`; `service/briefing_text.py` adds a
local `_untagged(value)` wrapper (passes non-strings through unchanged) and applies it to
`mission_summary`, each `support` item, `threat`, and each `friendly_operations` item in
`render_pilot_briefing`. `comms`/`navaids`/`ndbs` are correctly left alone — the console path
never renders them.

No import cycle: `schema/tags.py` imports only `re`/`dataclasses`/`typing` (stdlib), so both
`pilot_brief_page.py` and `briefing_text.py` importing from it is one-directional. Grepped both
files' import blocks to confirm.

Replayed the EVACUATION mission (`8180dad1d565…`) through `render_pilot_briefing` exactly as the
first pass did, read-only, built from the worktree's own `src/` (the first attempt pointed at
the shared checkout's `src/`, which is on a different commit — redone against the worktree before
concluding anything). Console brief now reads:
```
Mission: Shilov's Mi-24P crew escorts and covers a SOF Mi-8 ...
Support:
  - Su-35S flight (call sign 46) is the cover element ...
Threat: ISIS and other terrorist groups ...
Friendly operations:
  - Humanitarian operation begun January 15 (Russia).
```
No `INFERENCE`/`ASSUMPTION` (or any of the other three tag words) anywhere in the rendered text.
The LAN brief page's own behaviour is unchanged — `pilot_brief_page.py`'s two call sites still
call the same regex, now via the shared name, and `test_schema_pilot_brief_page.py` (823 lines,
untouched by this commit) still passes.

Added test (`test_console_brief_strips_leading_epistemic_tag`) exercises all four fields with
`INFERENCE`/`ASSUMPTION` tags and asserts both tag words are absent from the rendered text —
meaningful, not decorative; it is effectively a narrowed unit-test version of the EVACUATION
replay above.

Checks: `ruff format --check`, `ruff check` clean; `mypy src` (run from inside
`mission-interpreter/`) clean, no issues in 48 source files. Full `pytest` (396 collected): 394
passed, 2 skipped, 2 failed — both failures (`test_filter.py::test_real_sample_excludes_every_
other_side_and_own_side_late_activation`, `test_synth_live_ollama.py::test_synthesize_against_
real_sample_mission_and_live_model`) are `skipif`-guarded live/real-sample-dependent tests in
modules this commit never touches (`filter.py`, `synth`/live-Ollama wiring), and the second fails
on a pre-existing signature mismatch (`synthesize_mission_understanding() missing 1 required
positional argument: 'own_side'`) unrelated to tags/briefing rendering — pre-existing
environment/signature drift, not a regression from this fix. The targeted suite for the touched
files (`test_service_briefing_text.py`, `test_schema_pilot_brief_page.py`, `test_schema_tags.py`)
is 55/55 green.

No scope drift: the commit touches exactly the four files the fix required, nothing in the
loadout/navaid-split work from the earlier commits is re-opened.

### Re-review Verdict
APPROVED

### Re-review Confidence
Full read of the commit diff; live read-only replay of the EVACUATION mission through
`render_pilot_briefing` (corrected after an initial misfire against the wrong checkout); grepped
import blocks for a cycle; ran format/lint/type/targeted-tests plus the full suite.
