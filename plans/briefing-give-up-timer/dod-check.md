# Definition of Done: fix/briefing-give-up-timer

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Nothing here controls
real hardware.

**Verdict scope.** This DoD pass ran against branch `fix/briefing-give-up-timer`, tip `777f45ac`
(base `0da822ea`), verified via an isolated `git archive 777f45ac` snapshot (the branch tip was
checked out in the feature worktree `/Users/sg/Code/DCS-petrobrain-briefing-timer`). `git
merge-tree --write-tree main 777f45ac` reported a clean tree (`d266710b…`), so the merge to `main`
is clean. If the branch moves past `777f45ac` before merge, this verdict is stale and needs re-
running.

## Summary of the branch

A bug fix plus several live-testing fixes, no `plans/briefing-give-up-timer/plan.md` — the user's
own words are carried in commit messages instead (consistent with "testing debt accepted in
batches" / live-testing-driven work having no architect pass). Touches `body-layer`,
`mission-interpreter`, `world-model`.

1. **The actual defect** (`1e16d3c8`): `BriefingState.resolving_since_wall`
   (`body-layer/src/belief/briefing.py`) anchored the give-up clock only at the moment the full MI
   run was first requested, so a real multi-minute mission reading was abandoned at
   `MI_UNREACHABLE_GIVE_UP_S` (30 s) even while the MI service kept answering a status poll every
   2 s. Fixed: `_apply_status_result` now restarts the clock on every status answer while
   `state.phase == "running"`.
2. Bundled: a once-per-key stale-schema console warning (`mission-interpreter/service/store.py`),
   MI progress logging (`_stage` in `player_intent/main.py`, `service/runs.py`).
3. Review round 1 (`ea3c414c`, APPROVED WITH MINOR FIXES) → doc-fix (`ceb68813`).
4. A follow-on change (`1f025200`) dropped group-name search from world-model enrichment
   (callsigns are not place names; measured ~0.8 s/call × ~350 calls ≈ 286 s dead time per
   mission) but left a dead `unit_group` branch in `_build_important_locations` — re-review
   (`74bdb5b1`, NEEDS REVISION) caught it; fixed (`bce7011a`); re-review (`c17e61ee`) APPROVED.
5. Five more live-testing commits from the 2026-12-07/08 sortie (`74057aef`…`57f7d0f7`): legend
   colour named in plain words, MGRS added to the legend question and `describe_position`, weapon
   names with pylons/units in the printed brief (no 8000 m wind line), radio presets numbered from
   0 per cockpit/aircraft. Reviewed (`80b34c60`, APPROVED), performance (`c0485374`, APPROVED —
   MONITOR), security (`777f45ac`, APPROVED) as one batch per the project's "once per batch of
   stages" rule.
6. `b006c8bb`: the Reviewer's licensing flag closed — `weapon_names.py` now points at the existing
   LGPL-3.0 licence text (`_vendor/dcs_lua/LICENSE.txt`) and names pydcs as the source.

## Code Quality

Ran the **full** suite (including `slow`, in parallel via `pytest-xdist`) for every touched
subproject, against the isolated snapshot, each subproject's own venv symlinked in (not
committed):

| Subproject | format --check | check | mypy --strict | full test |
|---|---|---|---|---|
| body-layer | 249 files already formatted | All checks passed | clean, 102 files | **4055 passed, 4 xfailed** |
| mission-interpreter | 66 files already formatted | All checks passed | clean, 43 files | **227 passed, 4 skipped** |
| world-model | 123 files already formatted | All checks passed | clean, 74 files | **608 passed, 3 skipped** |

(mission-interpreter and world-model carry no `slow`-marked tests, confirmed by grep — the
unfiltered run above *is* the full suite, matching the numbers Reviewer's own `-m "not slow"`
passes already reported.)

Tested tree sha: `777f45ac` (all three subprojects at this tip). The merge can skip its own full
run if it lands this exact tree.

No unhandled errors/panics in data paths beyond what review.md/security.md already traced (every
new float parsed from untrusted `.miz` input runs through `_finite_float`/`math.isfinite` before
use — confirmed independently in security.md's Code Findings table). No debug `print`/`TODO`/
`FIXME`/`console.log`/`breakpoint()` introduced by this diff (grepped the full `src/` diff). The
only files touched under `plans/` are the three review/perf/security reports — no stray debug
artifacts.

## Scope & Correctness

- No `plans/briefing-give-up-timer/plan.md` exists — correct for this branch: a bug fix plus
  live-testing-driven refinements, decisions carried in commit messages and the dated sortie, not
  an Architect plan. `accepted-items-ledger.sh plans/briefing-give-up-timer` confirms: no
  `plan.md`, no `U<n>` ids, exits 0 (nothing to account for).
- No unplanned scope added silently — Reviewer's four passes each traced scope precisely (the
  `1f025200`→`bce7011a` dead-branch catch is the clearest example of this working as intended).
- No CLAUDE.md invariant violated: no LAN-boundary unguarded float (checked independently in
  security.md and re-confirmed by grep here), no world-model-authoritative-vs-external-GIS
  conflict (MGRS is a deterministic transform of DCS-truth lat/lon, not an external-source mix),
  no write to the DCS install, nothing staged under `world-model/data/`.
- All new/modified files staged: `git status --porcelain` at `777f45ac` would show a clean tree
  (verified via the archive export, which only exports committed content).

## Testing

Core logic covered: the give-up-timer fix ships
`test_row9_mi_answers_keep_a_long_run_alive` (exercises the real failure mode — repeated
`queued`/`running`/`awaiting_answers` answers past the old 30 s bound, then genuine silence — and
Reviewer confirmed it fails against the pre-fix code by re-reading the diff) and
`test_row9_status_for_other_key_does_not_restart_the_clock` (key-gating). The MGRS transform is
pinned against independent published references (equator/prime-meridian, the White House's known
grid), not against itself. Weapon-name/radio/loadout changes each ship a real-behaviour test in
the same commit (traced in review.md, not re-litigated here). No existing test was broken — the
full suite above passed clean.

## Documentation

- Reviewer findings: all addressed across four review passes (doc-fix, dead-branch removal,
  licensing note) — final verdict APPROVED on the `c17e61ee..57f7d0f7` batch, no outstanding
  Required Fixes.
- Accepted-items ledger: N/A (no `plan.md`, nothing to check — see Scope above).
- Non-obvious behaviour: the give-up-clock anchoring mistake and its fix are now in
  `notes/mission-start-and-reset-patterns-bl-15.md` (new bullet, see Notes Harvest below), plus
  the stale field docstring on `resolving_since_wall` itself was corrected in-code (`ceb68813`).

## Security

`plans/briefing-give-up-timer/security.md` exists and is **APPROVED**. One low-risk, non-blocking
finding (terminal-escape sequences in untrusted `.miz` text reaching the pre-existing,
unguarded `player_intent/console.py` sink) is explicitly left to the user's decision (A/B/C/D),
not blocking — recorded here, not actioned, per the security report's own framing. The separate
licensing note it passed through from review.md was closed by `b006c8bb` before this DoD pass.

## Roadmap/docs staleness check (no milestone owned by this branch)

Checked whether anything in a `ROADMAP/` entry or doc is now stale because of this diff:

- **`body-layer/ROADMAP/BL-15.md`** — its `#needs-flight` note (2026-12-05) described the give-up
  timer's *old*, buggy behaviour as the thing still awaiting a sortie. The sortie happened
  (2026-12-07/08), found the bug, and this branch fixes it — the entry was stale in not reflecting
  that. **Updated**: added a note describing the defect found and this branch's fix, kept
  `#needs-flight` (the fix itself is unflown), and pointed at the new acceptance card.
- **`mission-interpreter/ROADMAP/MI-7.md`** — same sortie produced the bundled weapon-name/radio/
  MGRS/legend-wording fixes to MI-7's own deliverable (the printed brief). **Updated** with a note
  and the same card link.
- Root `ROADMAP.md`'s status rows for both subprojects already say "no sortie yet" / "code-side
  done, no sortie yet" — still accurate, no milestone/phase changed, left unedited.
- `docs/acceptance/2026-12-05-bl15-stage2-card.md` case 5 (service genuinely unreachable) is a
  different code path from this fix and remains accurate; left alone as a dated record, per
  "supersession is marked by a review entry, not retroactive edits to a dated note."
- Checked `mission-interpreter/CLAUDE.md`, `world-model/CLAUDE.md`,
  `docs/concept/MISSION_INTERPRETER.md` for stale claims about group name-search, MGRS, or brief
  format — none found asserting anything this diff changed (same conclusion Reviewer's
  `c17e61ee..57f7d0f7` pass already reached).

## Acceptance boundary — what no fixture can reach here

Every test above proves the *mechanism*: the clock restarts on the right event, the MGRS transform
matches published references, the weapon-name table parses correctly. None of it proves the
*timing feel* in a real cockpit — whether "Briefing ready." arriving at minute 2 or minute 4 reads
as acceptable to a pilot waiting on the ground, whether the legend question's spoken MGRS is
intelligible read aloud by TTS rather than printed as text, or whether the radio-preset numbering
actually matches what the pilot sees on the real Mi-24P panel in DCS. A fixture that replays a
`status_result` sequence cannot distinguish "the clock is now correct" from "the clock is correct
and also feels right in the cockpit" — that gap is structural, not a testing gap this pass could
have closed.

## Acceptance Testing Plan

**Goal:** confirm the give-up clock no longer abandons a real multi-minute mission reading, and
spot-check the bundled live-testing fixes.

**Prerequisites**
- [x] Type-checked and importable — `mypy --strict` clean on all three touched subprojects (see
  Code Quality table above; re-confirmed in this pass, not assumed from review.md).
- [ ] Mac services up (`run-world-model-api.sh`, `run-mission-interpreter.sh`,
  `run-body-layer.sh`) and the Windows DCS side running a real mission.

**Test Cases** — published as an artifact card, exact commands run and verified where this agent
could run them (run-time behaviour against a live DCS/Ollama session could not be):
https://claude.ai/artifact/H87QFK4dgLxFPR6rxBVBcE
(source `docs/acceptance/2026-12-08-briefing-give-up-timer-card.md`).

## Acceptance testing: PENDING (live)

Per the project's batch-testing direction (2026-10-26), this does not gate merge. `#needs-flight`
is recorded on both `body-layer/ROADMAP/BL-15.md` and `mission-interpreter/ROADMAP/MI-7.md`,
pointing at the card above. It clears when a sortie confirms the card's test cases on `main`.

## Recurring-fix pattern (process signal)

This is the **eleventh** occurrence, across **five** features, of a pattern this role's own memory
already tracks (`project_recurring_stale_state_on_transition.md`): state meant to reset/restart on
a recurring event, anchored instead at a one-shot triggering event. The first ten were all in
body-layer's `optic_policy.py`/attack-run subsystem; this is the first instance outside that
subsystem entirely (`body-layer/src/belief/briefing.py`, with the triggering constant owned by a
cross-subproject MI/body-layer protocol), and the first a live sortie found rather than a role
pass — every pre-fix unit test exercised only a single short-lived `status_result`, never a
sequence spanning past the 30 s bound. Memory updated with this instance and a sharper process
signal: for any give-up/timeout/staleness clock, name explicitly which *recurring* event resets it,
and require at least one test with several samples spanning longer than the bound. This is process
debt (a category now seen eleven times) rather than a one-off miss — worth raising at Architect
time for any future clock/timeout mechanism, not only re-caught at Reviewer/Security/a live sortie
each time.

## DoD Verdict: **PASSED**

All mechanical checks pass on the exact tip `777f45ac`. No Required Fixes outstanding. Security
APPROVED. No scope drift. Acceptance testing PENDING (live) per the batch-testing rule — not a
merge blocker. Roadmap staleness found and fixed (BL-15.md, MI-7.md).
