## Definition of Done: BL-19 Set Mark

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; marks are in-game map positions spoken to a simulated Mi-24P crew member, nothing here
touches real hardware.

**This verdict is scoped to `feature/bl19-set-mark` at `1a0422baf7e3e1f5a4036ef3be2295d6380fb6cf`.**
Checked out in its own worktree, `/Users/sg/Code/DCS-petrobrain-bl19` (the agent's assigned
worktree `.claude/worktrees/agent-a0d80283ab3866c80` had been left on an unrelated, already-merged
branch — see "Worktree note" below). If the branch moves after this sha, the verdict is stale.

### Code Quality — PASS

Diff `f0ef35e7..1a0422ba` touches `audio-adapter/` and `body-layer/` (confirmed by
`git diff --name-only`, not assumed from the plan). Both ran in full, in this worktree, just now:

- **`body-layer`**: `ruff format --check` — 2 files would reformat (`research/2026-10-05-security-
  audit.md`, `research/2026-11-17-lupa-sandbox.md`), both confirmed **outside this branch's own
  diff range** (`git diff --name-only f0ef35e7..HEAD` does not list either — pre-existing,
  unrelated, already disclosed by Reviewer). `ruff check` — all checks passed. `mypy --strict`
  equivalent (`mypy src`) — clean, 103 source files.
- **`audio-adapter`**: `ruff format --check` — 83 files already formatted, clean. `ruff check` —
  all checks passed. `mypy src` — clean, 17 source files.
- **Full test suite** (`.claude/scripts/fast-tests.sh --full <sub>`, parallel via pytest-xdist):
  - `body-layer`: **4096 passed, 4 xfailed** (152 s). No flaky failure this run (Reviewer's own
    full run hit one unrelated, timing-sensitive flake that passed in isolation; not reproduced
    here).
  - `audio-adapter`: **628 passed, 2 skipped** (7 s).
  - Tested tree sha: `1a0422baf7e3e1f5a4036ef3be2295d6380fb6cf` (this branch's tip — a merge whose
    tree matches this sha can skip its own full run).
- **`tools/check_rules.py`**: standalone — `ok: 4 rule file(s) checked`. With
  `--adapter-python ../audio-adapter/.venv/bin/python` (the real wording/collision check,
  including `set_mark_snail`'s 26-word phonetic-alphabet word-set x2) — `ok: 4 rule file(s)
  checked`, no timeout, no collision.
- No unhandled errors/panics in data paths beyond what Security/Performance already assessed (see
  below). No debug prints or stray `TODO`s found in the diff (`git diff f0ef35e7..HEAD` read in
  full for the mark-related files during this check).

### Scope & Correctness — PASS

- Implementation matches `plans/set-mark/plan.md` (Amendments 1–2) and its two review-fix rounds.
  Every departure from the plan is flagged in `implementation.md`'s own "Departures from the plan"
  section (`mark.target_referent` for `[[BL-B102]]`'s referent form; the plan's own unmatchable
  comma replaced with the literal word "distance"; `MARK_MAX_DISTANCE_M` as an ordinary module
  constant rather than `tuning.*`, since that loader only exists in body-layer) — none are
  silent scope additions, all are reasoned and traced to a plan clause or a prior accepted answer.
  The one genuinely out-of-scope piece this milestone's own title still names — the map-feature
  form ("mark, village at 2 o'clock") — was never in this plan's scope at all (confirmed against
  `alignment.md`'s "Why"/"Player expectations", which never mentions it, and `plan.md`'s own Goal,
  "Three new command forms"); not a defect, but flagged in the roadmap entry rather than left to
  read as finished.
- No invariants violated: no-omniscience (marks are code-owned positions, never model-interpreted),
  module independence (no new cross-subproject import; `dcs-coords` reused, not re-derived),
  sane-values-always (every new numeric path — bearing, distance, snail digits — is bounds-checked
  before use; Security confirmed the NaN/Inf-at-Lua-boundary guard is live at every new action's
  wrapper).
- `git status --porcelain` on the feature branch itself (before this DoD pass's own roadmap/notes
  edits) was clean — confirmed via `git log` showing every stage as its own commit plus one fixup
  removing an accidentally-committed `.venv` symlink pair (implementation.md's own account,
  consistent with the commit log).

### Testing — PASS

- Core logic covered: control-point tests for `offset_from_mark`/`resolve_snail` (independently
  recomputed, not re-run against the function under test), the Caucasus cross-zone case, the
  Afghanistan cross-band case (added in review-fix round 3, closing Reviewer's own Required Fix
  1), the Kola duplicate-zone case, every `MARK_ACTIONS` wrapper through the real Lua sandbox, the
  ownship-history ring buffer (fake-clock oldest/newest/exact/empty), a `distance`/`snail_digits`
  slot test suite (18 tests across both), and a dedicated regression pinning the dotted-bearing-
  chain-is-not-a-decimal distinction (Amendment 2 Fix 1's "load-bearing qualifier").
- Tests are meaningful: Reviewer verified by mutation (restoring a struck-through mutated file and
  re-confirming the shasum match) that the round-2/3 fixtures actually catch the bug they claim to,
  not merely execute the code path; one disclosed exception (the Afghanistan/Syria north-to-south
  cross-band fixture proves the mutation is caught, not that a pilot could ever reach that specific
  failure inside the real map — logged as an optional, non-blocking refinement, not a required fix).
- No existing tests broken: full suites above are 100% green against the real shipped code (no
  skipped/xfailed test newly introduced by this feature beyond the ones listed in "Tests Added").

### Documentation — PASS

- Reviewer's two Required Fixes are both verified landed in this sha, not merely claimed:
  - **Fix 1** (`resolve_snail` fixing band to ownship's own value instead of enumerating
    `(zone, band)` pairs) — confirmed in `mark_geometry.py`: `_THEATRE_MGRS_BANDS` table, `bands =
    {ownship_band} | set(_THEATRE_MGRS_BANDS.get(theatre, ()))`, docstring updated to state the
    real Afghanistan/Syria band-straddle finding.
  - **Fix 2** (`body-layer/CLAUDE.md` still naming `mark_target` in the deferred-readback
    paragraph after the Lua-rule path stopped deferring) — confirmed: the paragraph now reads
    `~~mark_target~~` with a dated "superseded 2026-12-11" pointer to `plans/set-mark/review.md`
    Required Fix 2, per `docs/PROCESS.md`'s superseding convention (struck, not deleted).
  - Reviewer's final verdict on both fix rounds: **APPROVED**.
- Accepted-items ledger (`.claude/scripts/accepted-items-ledger.sh plans/set-mark`) reports U26,
  U27, U28 — all three **built**, not merely mentioned:
  - **U26** (keep `mark_target`'s existing selected-target rule, no new referent handling) — built
    as stated; the separate referent form (`mark.target_referent`) that implementation.md added is
    the pre-existing `[[BL-B102]]` mechanism threaded onto the new dispatch path, not a departure
    from U26's own answer.
  - **U27** (`MARK_MAX_DISTANCE_M` = 1,000,000 m) — built; confirmed as the literal value in
    `audio-adapter/src/rule_patterns.py` and kept in sync in `body-layer/src/rules/actions.py`'s
    own `ActionParam` ceiling (implementation.md notes this duplication explicitly, not hidden).
  - **U28** (PTT-release timestamp fallback chain: `t_ptt_release_wall` → `t_wall` → live sample
    only for non-voice callers) — built; confirmed in `body._poll_transcripts` and
    `CrewConsole.ptt_release_wall`'s own docstring, per the plan's own wording.
- `security-review.md` → named `plans/set-mark/security.md` in this repo's convention — exists,
  **APPROVED**, one non-blocking finding filed as `[[BL-B156]]` (not a required fix).
- Non-obvious behaviour explained: `mark_geometry.py`'s own docstrings now state the band-straddle
  finding directly (post-fix); `[[BL-B156]]` carries the NaN/Inf-via-unrelated-comparison finding;
  this DoD pass added the same two findings, generalised, to `notes/coordinate-transforms-and-
  projections.md`, plus two voice-grammar findings (punctuation-stripped-before-matching,
  fixed-width-slot-plus-splice) to `notes/voice-recognition-and-command-matching.md` — see
  "Knowledge harvest" below.

### Security — PASS

`plans/set-mark/security.md` — **APPROVED**. Batch covers Stages 1–6 + both fix rounds
(`f0ef35e7..1a754ccc`). No new dependency. Scope note applied correctly (LAN-peer-sends-well-
formed-command is out of scope per standing direction). One non-blocking finding
(`[[BL-B156]]`, NaN/Inf at an extreme offset passing harmlessly through an unrelated bounds
check) — filed, not required. No prompt-injection surface (mark data is plain floats/strings
through fixed templates, never model-interpreted).

### Performance — PASS

`plans/set-mark/performance.md` — **APPROVED**. The one risk the plan itself flagged as worth
measuring (R2, the 26-word phonetic word-set's effect on `compile_rules`) was measured directly
against the real 29-rule shipped set: +5.75 ms for all four `marks.lua` rules, well under 1% of
the 5.0 s `PUT /rules` timeout. `resolve_snail`/`offset_from_mark` measured at 0.071 ms/0.006 ms
per call even at Kola's worst-case 7-zone enumeration. No change requests.

### Accepted debt — unblock condition checked

No deferred item in this plan states a runnable clearing command (D10's waypoint-as-origin stub
and R3's Kola-duplicate-zone ambiguity are stated limitations, not conditional-on-a-check debt).
Nothing to execute here beyond what is already run above.

### Acceptance boundary — what fixtures structurally cannot reach

All testing above is against synthetic fixtures, a fake clock, and real `pyproj`/`dcs_coords`
arithmetic run outside DCS. **None of it can observe**: whether the *spoken* audio actually
transcribes each of the five wordings and the two numeric grammars (digit-by-digit vs. "point"
decimal, the no-separator bearing+distance case) the way the text-level tests assume Whisper will;
whether PTT-release timing in a live cockpit — not a fake clock — actually lands within the "a few
seconds is OK" tolerance U28 accepted; whether a pilot speaking the 26-word phonetic alphabet under
real radio/engine noise matches as cleanly as the synthetic collision-check corpus did; and whether
"mark N" read back aloud is actually distinguishable from "mark N" for an adjacent N in the noise
of a real cockpit. This is a flight, not a fixture question — the acceptance card below is the
first real check of any of it.

### Acceptance Testing Plan: BL-19 Set Mark

**Published card (use in flight):** https://claude.ai/artifact/LVHvtqiiRLW5TodSwfEigc — source of
truth and full prose version: `docs/acceptance/2026-12-11-set-mark-card.md`.

**Branch to test: `main`** (this feature merges automatically on this PASSED report, per root
`CLAUDE.md` "Workflow"). Checkout: `git checkout main && git pull` (wherever `main` is parked) and
deploy per the usual petrobrain run-scripts.

**Goal:** verify the five mark forms — "mark here" (and its variants), "mark target", "set mark
from mark/waypoint N bearing/heading B distance D", "set mark snail L L D-D-D" — each produce the
correct position and the single "mark N" readback, and that failure cases split correctly between
"say again" (not understood) and "unable, <why>" (understood but cannot do it).

**Prerequisites**
- [ ] Type-checked and importable: `cd body-layer && .venv/bin/mypy src` — ran above, clean.
      `cd audio-adapter && .venv/bin/mypy src` — ran above, clean.
- [ ] Mission loaded with `--mission-memory <path>.jsonl` (or whatever flag this sortie's run
      script already uses) so marks are inspectable afterward.
- [ ] Fly from an in-flight start, straight and level, per `[[project_probes_flown_air_start]]`.

**Test Cases**
1. Say "mark here" (also try "mark this position", "remember this location", "mark current
   position") — expect "mark 1." each time, and (if the log shows it) a position close to
   ownship's actual position at PTT release.
2. With a target selected (lock/track a contact per the normal attack-run flow), say "mark
   target" — expect "mark 2."
3. Say "set mark from mark 1 bearing 045, distance 1 5 km" — expect "mark 3.", at roughly 15 km
   (not 1.5 km) from mark 1 along a 045° grid-north bearing.
4. Say "set mark from mark 1 bearing 045, distance 1 point 5 kilometers" (or "1.5 kilometers") —
   expect "mark 4.", at roughly 1.5 km from mark 1 — confirming the 15 km vs 1.5 km distinction
   this feature's Amendment 1 exists specifically to get right.
5. Say "set mark snail Charlie Uniform 5 dash 1 dash 6" — expect "mark 5." at the centre of that
   snail cell (cross-check against the F10 map or raster chart viewer's own snail grid if
   practical).
6. **Caucasus cross-zone/cross-band probe** (only if flying Caucasus): fly near the Kobuleti/
   Kutaisi area (zone 37/38 boundary, ~42°E) and say a snail square you can read off the chart on
   the far side of that boundary from your own position — expect it to resolve to the correct
   square, not "unable, not on this map."

**Edge Cases to Probe**
- Say "set mark from mark 99 bearing 045, distance 1 km" (no such mark) — expect "unable, no
  mark 99." (dynamic wording, not a fixed template).
- Say "set mark from waypoint 1 bearing 045, distance 1 km" — expect "unable, no waypoints yet."
  (deferred to `[[BL-B143]]`, not a defect).
- Say a snail reference with a "0" digit ("set mark snail Charlie Uniform 0 dash 1 dash 6") —
  expect "say again" (grammar non-match), not "unable."
- Say something garbled or off-grammar in the middle of a mark command — expect "say again," not
  a wrong mark or a crash.
- Say a distance well past any sane bound (e.g. a misheard huge digit run) — expect "say again"
  (grammar ceiling, `MARK_MAX_DISTANCE_M`), not an unbounded computation or a mark far off the map.

**Pass Criteria**
All five forms above produce the expected "mark N" readback and (where the log can confirm it) the
expected position; the unable/say-again split matches the cases above; no crash, no silent no-op,
no regression in the pre-existing flight-control commands this same rule engine also serves.

### Verdict

**DoD: PASSED** (at `1a0422baf7e3e1f5a4036ef3be2295d6380fb6cf`).
**Acceptance testing: PENDING (live)** — tag `#needs-flight` set on `body-layer/ROADMAP/BL-19.md`;
card above names `main` as the branch to fly, per 2026-10-26 standing direction (do not block the
merge on a flight the user has not yet performed).

### Milestone question

Does BL-19's completion (for the three forms it actually scoped) change what the next milestone
should be, or invalidate a downstream assumption? **No invalidation** — `[[X-T29]]`'s own ordering
already has BL-B154 (one flight law) → WM-M11 Stages 3/5 → BL-B144 ahead of row 5 (this milestone);
BL-19 was taken in its own branch without displacing that order, matching how BL-15 Stage 2 was
also taken ahead of its place. **One thing this milestone's own completion surfaces for whoever
plans next**: "scan near mark N" and "fly to mark N" — the whole stated reason marks exist
(`alignment.md`'s "Why") — are not yet built. Marks now exist and are numbered/readable, but
nothing yet *consumes* one. That consumption is the natural next step for this command family,
separate from the still-open map-feature form and from `[[BL-B143]]`/`[[BL-B155]]`'s own pieces.

### Worktree note (for the record)

This agent's assigned worktree (`.claude/worktrees/agent-a0d80283ab3866c80`) was on an unrelated,
already-merged branch (`worktree-agent-a0d80283ab3866c80`, carrying the just-merged BL-17
multi-pattern commits) rather than `feature/bl19-set-mark`. The feature branch was already checked
out in its own separate worktree, `/Users/sg/Code/DCS-petrobrain-bl19`, at exactly the expected
tip. All DoD work in this report was done there instead — the correct tree for this feature, just
not the directory this agent was launched into. `body-layer/.venv`/`audio-adapter/.venv` symlinks
(to the main checkout's real venvs, since this worktree had none) were created to run the checks
and removed again before this commit.

### Files touched by this DoD pass

- `plans/set-mark/dod.md` (new, this file)
- `body-layer/ROADMAP/BL-19.md` (marked done for the three scoped forms, `#needs-flight`, open
  items named)
- `body-layer/ROADMAP/body-layer-roadmap.md` (BL-19 index line updated)
- `ROADMAP.md` (body-layer status row)
- `todo/todo/X-T29.md` (row 5 state updated for accuracy)
- `notes/coordinate-transforms-and-projections.md` (two new bullets)
- `notes/voice-recognition-and-command-matching.md` (two new bullets)
