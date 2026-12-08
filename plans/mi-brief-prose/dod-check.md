# DoD Check: MI-8 (`mi-brief-prose`)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
checked below concerns a simulated mission file served over a LAN desk page and a simulated
Mi-24P crew; nothing here controls real hardware.

**Verdict is scoped to `047089a1`** (tip of `feature/mi-brief-prose` at dispatch). HEAD before this
pass was `a4b98dab` (`fix/briefing-give-up-timer`, already merged), a strict ancestor of
`047089a1` — confirmed by `git merge-base` and `git merge --ff-only 047089a1` (fast-forward, no
conflict, 61 files, 7053/108). `git merge-tree --write-tree main 047089a1` also reported no
conflicts against current `main` (single tree sha, exit 0). If the branch moves past `047089a1`
before merge, this verdict does not cover the new commits.

## Code Quality

Touched subprojects, from the diff: **mission-interpreter** (all substantive source), **body-layer**
(one pinning test, `test_relevance_radius_pin.py` — no body-layer source changed). `.venv` symlinked
from the main checkout into this worktree for both, removed before finishing; never committed.

| Subproject | ruff format --check | ruff check | mypy --strict | fast-tests.sh --full |
|---|---|---|---|---|
| mission-interpreter | clean, 76 files | all checks passed | clean, 48 source files | 312 passed, 5 skipped |
| body-layer | clean, 250 files | all checks passed | clean, 102 source files | 4056 passed, 4 xfailed |

(mission-interpreter's own re-reviews already reproduced these at intermediate tips — 299/5 after
the comms fix, 301/5 after the performance fix; the 312/5 figure above is the full count at the
final tip, run fresh in this pass, not copied from a review.)

Also reproduced in this pass: `node --check` on the inline `<script>` extracted from
`mission-interpreter/static/index.html` — clean.

- No unhandled errors/panics in data paths — Reviewer confirmed `math.isfinite` guards on every new
  float path (`_mgrs_for`→`_mgrs_from_world_ref`, `_nearest_own_waypoint_index`,
  `is_point_relevant_to_route`); re-checked by grep, no new unguarded parse point in this diff.
- No debug output / stray TODOs — `git diff a4b98dab..047089a1 -- mission-interpreter/src
  body-layer/src | grep -n "TODO\|FIXME\|XXX\|print(\|console.log\|pdb.set_trace\|breakpoint("`
  (excluding the page's own template literals) returns nothing.
- All new files staged — confirmed via the fast-forward's own file list (above) and `git status
  --porcelain` (clean except the two `.venv` symlinks, removed before this report was written).

## Scope & Correctness

- Matches `plans/mi-brief-prose/plan.md`'s six-stage Implementation Plan — confirmed by both
  reviews (`review-stages0-3.md`, `review-stages4-6.md`, both APPROVED) stage by stage against the
  plan, `explore-notes.md`'s verbatim answers, and `alignment.md`/`plan-alignment.md`'s expectations
  (final verdict ALIGNED, including the whole-plan amendment-interaction check for the two
  amendments since the first alignment pass).
- No unplanned scope added silently — three deviations (Follow-fold lead-route-only scope, raw
  `Unit.type` string for ground-unit naming, `weapon_short_names.py` as its own module) are each
  named and judged correct in `review-stages4-6.md`'s "Deviation judgments," not silent.
- No invariants from CLAUDE.md violated — checklists in both reviews explicitly walk no-omniscience
  (threat line emits only category phrases, never a unit type/count/position), sane-values-always
  (finite-float guards on every new geometry path), module responsibility (`schema` doesn't import
  `service`; `miz` doesn't import `schema`/`service`), provenance (`NavLeg.to_mgrs` is a plain
  world-model lookup result, same convention as existing code), and the "file over prose" rule
  (comms/NDB numbers verified verbatim against the model's own input text before display, added in
  the required-fix re-review).
- All new files staged — see above.

## Testing

- Core logic covered: `test_filter_relevance.py` (25 tests, boundary-exact + six real-CSAR-mission
  cases including the three documented plan/reality discrepancies), `test_schema_threat_line.py`
  (8), `test_schema_briefing_facts.py` (four new fold/target/ground/MGRS tests plus the comms/ndbs
  verbatim-check tests added in the re-review), `test_schema_pilot_brief_page.py` (new, 211 lines:
  relevant-only filters, threat reconstruction, short-name loadout, comms/ndbs passthrough, nav MGRS,
  no-`briefing_facts` degrade path), `test_service_server.py` (full `/brief/current` lifecycle:
  404s, 200, images, path traversal), `test_miz_weapon_short_names.py`, `test_miz_radio_presets.py`,
  the cross-subproject `test_relevance_radius_pin.py` anchor pin.
- Meaningful, not decorative — both reviews mutation-checked a sample directly rather than trusting
  the pass/fail alone (performance re-review reverted each fix in a scratch copy and confirmed the
  covering test goes red; the comms-verbatim re-review probed the bypass surface by hand — comma
  decimal, trailing zero, trailing unit, range — confirming none gets an invented number accepted).
- No existing tests broken — `test_service_briefing_text.py`'s loadout test was updated to the new
  short-name output, correctly flagged as a plan-mandated behaviour change rather than a silent
  rewrite (escalation-rule check, per `review-stages4-6.md` item 5); `test_r863_and_r828_presets_...`
  still passes unmodified against the moved radio-presets table.

## Documentation

- Reviewer findings addressed — `review-stages0-3.md`: APPROVED, no required fixes.
  `review-stages4-6.md`: APPROVED WITH MINOR FIXES, no *required* fix in the first pass (one
  Optional Refinement — comms/ndbs verbatim check — was upgraded to required by the main loop and
  closed in the `22f1edd2` re-review, APPROVED). The performance change request (`53c8e698`) was
  re-reviewed and APPROVED. All re-reviews reproduced their checks directly rather than trusting the
  implementer's report.
- Accepted-plan-decision ledger — `.claude/scripts/accepted-items-ledger.sh plans/mi-brief-prose`
  reports U1–U4 "not yet answered (no `**Answered` line)." This is a citation-format miss, not a
  behavioural gap, confirmed by reading `plan.md`'s own "Decisions Requiring User Input" section
  directly (lines 411–437): **"Settled 2026-12-08 on the recommendations below"** — user: *"when fix
  branch merges, go ahead and implement MI-8 unless there's something critical to ask"*; none judged
  critical; all four take the stated recommendation. Accounted for individually:
  - **U1** (`has_manpads` as a second keyword exception on `type_prior`) — **built**, as recommended.
    `review-stages0-3.md`'s Optional Refinements confirms by hand: `has_manpads` built exactly as
    recommended; covered by 3 dedicated tests.
  - **U2** (`PLAYER_BUBBLE_RADIUS_M` copied literal, pinned) — **built**, as recommended.
    `review-stages0-3.md` confirms `_LOW_ALTITUDE_CEILING_M = 800.0`-style pinned-literal pattern;
    cross-subproject anchor pin (`body-layer/tests/test_relevance_radius_pin.py`) is the pinning
    test the recommendation asked for.
  - **U3** (800 m altitude ceiling, treated as whatever `RoutePoint.alt`/`FriendlyWaypoint.altitude_m`
    already is, no ASL→AGL conversion) — **built**, as recommended. Confirmed in
    `review-stages0-3.md`'s checklist and `performance.md`'s risk list, which both treat the value as
    already in place with no new conversion added.
  - **U4** (accept the `category == "static"` gap for fixed-target naming, don't add a keyword list)
    — **deferred, by design, as recommended**. `review-stages4-6.md`'s Optional Refinements names
    this explicitly as a named, accepted risk ("U4 was explicitly settled by the user: 'accept the
    gap for now'"), not silently dropped — it is Stage 4's own documented limitation, carried in the
    plan's own Risks section.

  All four are therefore **built or deferred-by-design**, none unmentioned or silently open.
- Non-obvious behaviour explained — `research/2026-12-08-pilot-brief-real-bytes.md` records every
  new byte-shape claim against the real CSAR mission (image fields, `mapResource`, `Follow`/
  `AttackGroup`/`Orbit` task shapes, `Group.category`) and the three measured plan/reality
  discrepancies. `weapon_short_names.py`'s placement (own module, not appended to the generated
  `weapon_names.py`) is explained in both the module and in a one-line pointer added to
  `tools/generate_weapon_names.py`'s own docstring, matching this project's generated-file-overwrite
  convention.

## Security

`plans/mi-brief-prose/security.md` — **APPROVED**. One finding filed non-blocking:
[[MI-B6]] (`mission-interpreter/ROADMAP/MI-B6.md`) — the new `GET /brief/<key>/images/<n>.png`
route repeats the same unguarded-decompression ([[MI-B5]]) and narrow-exception-catch ([[MI-B2]])
shapes at a new, GET-repeatable site. Confirmed not a path-traversal or cross-file-disclosure issue
(zipfile does an exact-match dict lookup inside the already-open archive; cannot escape to the
filesystem). Threat model per standing project direction (LAN peer sending a command/value is not a
threat; only OWASP-style injection/parsing/resource-exhaustion counts) — this is squarely that
category and correctly filed, not waved through.

**Process signal, not a blocker**: this is the *third* site carrying the same
unguarded-`archive.read`/narrow-exception shape (`MI-B2`, `MI-B5`, now `MI-B6`), each filed at a new
call site rather than at the one underlying fix location (`miz/reader.py::_read_zip_members`'s own
decompression-size cap, still open). The security agent's own memory
(`project_mi_brief_prose_security_2026_12_08.md`) already names this generalized pattern ("a new LAN
route re-exposes an old reader-site gap"), so no new memory is written here — but it is worth
surfacing to the user as a recurring category: a single fix at the shared read primitive would close
all three filed items at once, rather than waiting for a fourth call site to repeat it again.

## Performance

`plans/mi-brief-prose/performance.md` — initial verdict **NEEDS MITIGATION** (one required fix: the
redundant `describe_position` double-fetch in `_build_nav_table`/`_build_friendly_ground`, 136.8 ms
mean/call, a real measured cost, not hypothetical) plus one main-loop **MONITOR** decision (static
scenery groups polluting `friendly_flights`). Both re-entered the loop (Implementer → Reviewer) per
`AGENTS.md`'s "change request re-enters the loop" rule and were closed in the `53c8e698` re-review:
**APPROVED**. Everything else in the batch: APPROVED or APPROVED–MONITOR (LAN page load-once
pattern, serialized world-model enrichment calls carried forward unchanged, relevance geometry —
all judged no credible risk at this project's stated scale).

## Executing the unblock condition of accepted debt

MI-B6's own fix note names a concrete reuse ("MI-B5's own fix, once applied, covers the shape to
reuse" for the size-cap check). MI-B5 itself is **not yet fixed** — there is no "run this and it
clears" command to execute for either MI-B6 or MI-B5 at this time; both are filed, non-blocking
backlog items with a stated fix shape, not a deferred-pending-a-trigger-condition item. No clearing
condition exists yet to execute.

## Acceptance Boundary — what this feature's fixtures structurally cannot reach

The synthetic fixture and the real CSAR `.miz` prove: parsing, filtering, geometry, and page
rendering are each individually correct against known byte shapes. **What no fixture here can
prove:**

- **Whether the page is legible and useful to a pilot who is about to fly, not just structurally
  correct.** Section order, wording, and information density were validated against a mock
  (`mock-9.html`, user: *"That is a good condensation"*) and the real CSAR mission's rendered output
  — but never against the live service with a live Ollama model in the loop, where `comms`/`ndbs`
  prose condensation quality depends on the model's actual output, not a fixture's scripted one.
- **Whether `GET /brief/current` resolves the mission the pilot actually just started**, on the real
  collector→MI `PUT /missions/{key}` pipeline, across the LAN, not the in-process `RunManager` test
  double.
- **Whether the "relevant allied flights only" filter reads right to a pilot looking at a real,
  busy mission** — the CSAR sample happens to have 459 flights and 5 ground groups; whether the
  filtered-down page still reads as "the right handful," as opposed to merely "fewer than before,"
  is a judgment only a flight can make.
- **Image rendering from a real `.miz`'s actual `l10n/DEFAULT` picture files** over the LAN, through
  a real browser — `test_service_server.py` exercises the HTTP contract, not what the images
  actually look like rendered.

This class of gap is the same one the F10-vocabulary worked example names: a fixture proves the
code does what it says; it cannot prove the code is pointed at what the pilot needs, or that the
result reads well to a human under the stress of actually flying.

## Live Verification — PENDING (live)

Not yet flown. Carries `#needs-flight` on `mission-interpreter/ROADMAP/MI-8.md`. Acceptance card
published, naming `main` as the branch to test, with the exact run command and URL:
https://claude.ai/artifact/EBo7zEnVipKs6zrisrZWjW (source: `docs/acceptance/
2026-12-08-mi8-brief-prose-card.md`/`.html`). Per 2026-10-26 user direction, this does not gate the
merge — the main loop merges on this DoD PASSED report and the live check is carried forward as
flight debt.

## Overall Verdict: **PASSED**

No FAILs. Security and Performance both APPROVED at this batch (after their respective re-review
loops closed). All checks reproduced directly in this pass (not copied from a report). The only
open item is live acceptance, carried as `#needs-flight`, consistent with project direction that
live testing does not gate a merge.
