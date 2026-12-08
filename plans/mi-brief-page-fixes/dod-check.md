# Definition of Done: mi-brief-page-fixes (DCS World video game add-on)

Verdict: **PASSED**

Scoped to tip `15a96d0ec2afdca50018cf3bbd27549e70462cb8` (`feature/mi-brief-page-fixes` merged
with current `main`, which this branch already had merged in before DoD ran — this worktree
fast-forwarded cleanly from `main` at `2ede5c4c` to that tip, no merge conflict, no divergence to
reconcile). This verdict describes that commit; if the branch moves again before merge, re-run.

Touched subproject: **mission-interpreter only**. (The world-model changes visible in `git log`
came in from `main`, already DoD-passed there on their own branch — not retested here.)

## Acceptance boundary — stated up front

This DoD pass, and the Reviewer/Security passes before it, verified the page's HTTP contract,
its field shapes, and its rendering logic against synthetic fixtures and a **replay of one real
stored mission's `understanding.json`** (read-only, no live Ollama, no live DCS). What none of
that can reach:

- **Whether the condensed, now-reorganized page reads well to a pilot glancing at it between
  tasks** — layout density, whether "Allied operations"/"Navaids" read naturally as section
  names, whether the two-column radio tables are easy to scan at a glance. A fixture proves the
  JSON shape is right; it cannot prove the page is pleasant to use.
- **Whether a *fresh* MI-4 run (live Ollama) actually stops writing "R-863 radio, ch 0" in its
  comms prose now that the system prompt says not to.** The strip-regex is proven to work on
  text that already contains the redundant phrase (old stored readings); the prompt-tweak half
  of the fix (item 1 of the implementation log's follow-up) has not been exercised against a
  live model — only traced against `synth/synthesize.py`'s verbatim-number check by reading code.
- **Whether the real mission's own loadout/comms/friendly-ground numbers, reproduced here from
  the already-stored `understanding.json`, still match once that mission is freshly re-run** with
  the new `mission_name` field populated (currently `null` on the old stored reading — see
  implementation log Finding 3).

None of this blocks merge (user direction, 2026-10-26); it is carried as `#needs-flight` on
`mission-interpreter/ROADMAP/MI-8.md` and named on the updated acceptance card below.

## Code Quality

- [x] **Format**: `ruff format --check src tests` (mission-interpreter) — clean, 77 files already
      formatted.
- [x] **Lint**: `ruff check src tests` — all checks passed.
- [x] **Type check**: `cd mission-interpreter && .venv/bin/mypy src` (strict, run from inside the
      subproject per its own `CLAUDE.md`) — clean, 48 source files.
- [x] **Full test suite**: `.claude/scripts/fast-tests.sh --full mission-interpreter` (parallel,
      pytest-xdist) — **346 passed, 5 skipped** (5 skips are the pre-existing gitignored-real-
      sample-mission guards, unrelated to this feature). Tested tree sha: `15a96d0ec2afdca50018cf3bbd27549e70462cb8`.
- [x] No unhandled errors/panics in data paths — Security's deep analysis (below) traced every
      new string sink and regex; nothing new introduced.
- [x] No debug output left in committed code — checked `git diff eb8d7752..37fc0956 -- src static`
      (the feature's own commits, excluding the unrelated merge/docs commits) for
      `print(`/`console.log`/`TODO`/`FIXME`/`debugger;`: zero hits. (The one `print(` in the wider
      merge range belongs to the unrelated, already-merged `fd27e649` startup-URL commit from
      `main`, not this feature.)
- [x] No leftover debug code or TODO comments introduced by this feature.

`mission-interpreter/.venv` was symlinked in from the main checkout's own `.venv` to run these
checks from this worktree, and removed again before staging/committing (`git status --porcelain`
confirmed clean both times).

## Scope & Correctness

- [x] Implementation matches the user's verbatim feedback
      (`docs/acceptance/2026-12-08-brief-page-feedback.md`) plus its same-day amendment ("bring
      the *what they do* text into the table") — all nine numbered items addressed per
      `plans/mi-brief-page-fixes/implementation.md`, confirmed independently by two Reviewer
      passes (`review.md`, `re-review.md`), both APPROVED with **no required fixes**.
- [x] No unplanned scope added — the follow-up commit (`37fc0956`) implements exactly the three
      items the Reviewer's own "Optional Refinements" named plus one user-flagged duplicate
      (double-printed radio/channel on the Skala line), not new scope.
- [x] No CLAUDE.md invariants violated — "file over prose" (every fact code can derive — channel,
      frequency, count, callsign — comes from the mission file, never the model's wording) is
      explicitly re-verified in both reviews and the security pass; no unverified forum/community
      claim encoded; no multiplayer scope added; nothing here touches aircraft control, so "sane
      values, always" doesn't apply to this feature's own code (it's offline page-rendering, not
      an action).
- [x] All new/modified files staged — this worktree fast-forwarded onto an already-clean branch;
      `git status --porcelain` is empty throughout this pass except for the symlinked `.venv`,
      removed before each check-in.

## Testing

- [x] Core logic covered: `total_round_count`/`loadout_display_items` (ATGM pairing),
      `_split_comms`/`_match_flight_line` (comms-table split and role matching),
      `_friendly_ground_sort_key` (waypoint-ordered sort), `_radio_presets_cockpit`
      (R-863/R-828 reshape), `BriefingFacts.mission_name`/own-flight Follow/Escort fold — all
      have dedicated unit tests (full list in `implementation.md`'s "Tests Added" sections).
- [x] Tests are meaningful: each new test traces to a specific numbered feedback item or a named
      edge case (e.g. `test_total_round_count_zero_pylons_is_none_not_zero`,
      `test_channels_for_frequency_rejects_non_finite_stored_frequency` — the counterfactual
      Security also independently re-checked), not decorative renames.
- [x] No existing tests broken: full suite 346 passed / 5 skipped (same 5 pre-existing skips as
      before this feature).

**Independently reproduced against the real mission, live, this DoD pass** (not just trusting the
implementation log's quoted output) — rendered `build_pilot_brief_json` directly against the
user's stored `understanding.json` (`97f5efc0ab25...`), read-only, no server, no mutation:

```
mission_name: null            (old stored reading predates the field — matches Finding 3)
Loadout.items: ["4 x 9M114 Shturm (pylons 1, 2, 5, 6)", "40 x S-8KOM (pylons 3, 4)"]
Comms: "FARP ACHIGVARA (callsign 'Skala') - 127.5 MHz - FARP contact." radio_channels=["R-863 ch0"]
Allied operations flights: 108 Mi-8MT/1/Transport, 648 Su-27/2/friendly air cover,
  111 Mi-24P/2/prior-strike pair, 803 Su-25/2/coordinate.../ 218 Mi-24P/1/CAS
Friendly ground: 11 entries, sorted by nearest waypoint (0,0,0,0,1,2,2,3,3,3,3), no group names/IDs
navaids: []
radio_presets: {"R-863": [...], "R-828": [...]}, R-863 ch0 = 127.5 MHz
```

All match the implementation log's own quoted figures exactly.

## Documentation

- [x] **Reviewer findings addressed**: both `review.md` and `re-review.md` are APPROVED with
      **"Required Fixes: None"**; the three Optional Refinements plus the user-flagged duplicate
      were all picked up in the follow-up commit anyway (Skala double-fact fix, the
      `total_round_count` ownship-only comment, both `math.isfinite` guards) — see
      `implementation.md`'s "Follow-up" section and `re-review.md`'s point-by-point confirmation.
      The remaining two Optional Refinements (regex name-set derivation, per-frequency-not-per-
      line gating) are both explicitly left open as non-blocking, correctly — neither is a
      required fix and neither is exercised by any mission seen so far.
- [x] **Accepted-items ledger**: `.claude/scripts/accepted-items-ledger.sh plans/mi-brief-page-fixes`
      exits 0, no gap. This feature has no `plan.md` with numbered `U<n>` decisions — it is a
      direct feedback → implementation → review flow over nine small, already-fully-specified
      fix items (the user's own verbatim wording *is* the spec), with no Architect stage and no
      open decision put to the user mid-build other than the one item ("own-flight pairing")
      which the acceptance doc itself resolved as **choice C** (leave to pilot editing, no code
      change) and the Reviewer confirmed as "resolved, not outstanding." Nothing is unaccounted
      for.
- [x] Non-obvious behavior explained: the ATGM-pairing halving assumption, the per-line (not
      per-frequency) strip-regex gating, and the ownship-only scoping of `total_round_count` are
      each documented either as a code comment (ATGM halving) or explicitly flagged as a known,
      narrow limitation in the implementation log and both review files — nowhere silently
      assumed.

## Security

- [x] `plans/mi-brief-page-fixes/security.md` exists, **APPROVED**, no required fixes. Deep
      analysis scoped to `eb8d7752..37fc0956` (this feature's own commits): every new mission/
      model-derived string confirmed to reach the DOM only via `textContent` (no `innerHTML`
      sink), the three new regexes checked for catastrophic backtracking (none, plus an actually-
      run ~440KB adversarial-string timing check), `math.isfinite` guards confirmed present on
      both new float reads, no new dependency, no prompt-injection path beyond "a misleading line
      of prose displayed" (no code execution, no further LLM/tool call fed by matched text).
      Performance pass explicitly skipped (page-rendering changes only, no hot path) — consistent
      with this feature being a single stage built in one batch.

## Run-the-unblock-condition check

This feature carries one deferred item from the acceptance doc itself: own-flight pairing
(assumption 2/3) does **not** fire on the real CSAR mission because its `.miz` carries no
`Follow`/`Escort` task linking group 220 to 218 — the user's own choice C (`aec52956`) is to leave
this to pilot editing of the mission, not a code fix. There is no "unblock command" to run for a
waived item — choice C is a closed decision, not a pending condition. The one thing that *could*
have had an unblock condition — Assumption 4 (stop the model writing the redundant radio/channel
fact) — was itself built in the follow-up commit and re-verified above, so nothing is left in a
"wish" state.

## Milestone-boundary question

Does this change what the next milestone should be, or invalidate a downstream assumption? **No.**
This is a fix pass on an already-complete milestone (MI-8), triggered by the user's first real
flight test of it; mission-interpreter has no further planned stage beyond MI-8, and nothing here
changes the shape MI-8 already committed to (the HTTP contract, the page's field names beyond the
renames the user explicitly asked for, or the schema version). Recorded as a follow-up on the
existing `MI-8.md` entry, not a new milestone entry.
