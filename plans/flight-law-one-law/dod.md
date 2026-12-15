# Definition of Done: BL-B154 — the one flight law (Stages 0-8)

DCS World video game add-on; the simulated Mi-24P. Nothing here controls real hardware.

**Verdict scoped to tip `f2bbd710`** on `feature/bl-b154-one-law` (base `main` at `582f2986`). If
the branch moves after this report, the verdict is stale and does not carry forward.

## Verdict: PASSED

## Scope

The single DoD for all of BL-B154 (Stages 0-8), per user direction 2026-12-04: Reviewer runs per
stage, Performance/Security/DoD run once for the whole change. Reviews on file, all APPROVED:
`review-stage0.md` through `review-stage8.md` (plus the amendment chain), `review-performance.md`,
`review-security.md`. Card 14 (the live-acceptance card for Stage 8) was explicitly skipped by the
user (U115, 2026-12-15, verbatim: *"skip completely. I will fly test and come back with
observations."*) — so live acceptance of the merged law is carried as `#needs-flight`, not a DoD
blocker, per root `CLAUDE.md`'s "Live verification happens in bursts" rule.

## Code Quality

**Diff `main...HEAD` touches two subprojects with code:** `aircraft-layer` and `body-layer` (plan
and docs files also touched, no code elsewhere). Checked against
`.claude/scripts/subprojects.sh --code`.

| Subproject | ruff format | ruff check | mypy --strict | fast-tests.sh --full |
|---|---|---|---|---|
| aircraft-layer | clean (107 files) | clean | clean (32 files) | **2107 passed, 16 xfailed** |
| body-layer | clean (275 files) | clean | clean (106 files) | **4379-4380 passed, 4 xfailed** (see below) |

Lua: `luac5.1 -p` on every touched file passes (confirmed by Reviewer at Stage 8; re-confirmed by
`ruff`/`mypy` covering the Python side here).

**body-layer full suite: three parallel-load timing flakes across three runs, never a real
failure.** `fast-tests.sh --full body-layer` runs `pytest -n auto` (parallel via pytest-xdist).
Three separate full runs each failed exactly one or two tests, always in
`tests/test_mission_reading_client.py` (plus once in `test_body.py`'s
`test_crew_text_poll_loop_survives_a_raising_poll_and_keeps_going`), and every failing test passed
when re-run alone or when the whole file was run serially (`pytest tests/test_mission_reading_client.py -q`
→ 10 passed). `test_mission_reading_client.py` is byte-identical to `main` (`git diff main...HEAD`
empty on that path) — confirmed, not assumed. This matches the Implementer's own Discovery 5
(review-stage8.md) and the task brief's known item: a parallel-run timing flake pre-existing on
`main`, not a regression from this branch. **Not the two pre-flagged known items** (research-file
ruff complaints) — those are separate and also confirmed pre-existing below.

**Pre-existing, unrelated, confirmed identical to `main` (not this branch's):**
- `body-layer/research/2026-10-05-security-audit.md` and
  `aircraft-layer/research/2026-10-06-unit-id-join-reduce.py` both fail `ruff format --check` —
  `git diff main...HEAD` on both paths is empty; untouched by this branch.

**No debug output, no TODO/FIXME introduced.** `git diff main...HEAD -- aircraft-layer body-layer -- '*.py' '*.lua'`
grepped for `TODO`/`FIXME`/`XXX`: zero hits added. Stray `print(...)` hits in the diff are Lua
driver-script string literals embedded inside Python toy-plant test fixtures (e.g.
`test_flight_control_goals.py`), not production debug output — confirmed by reading the
surrounding test code, not by the grep alone. No `log.debug`/`print`/`io.write` added to
`aircraft-layer/src`, `aircraft-layer/dcs-export`, or `body-layer/src`.

**No new dependency.** Security's deep analysis confirms it (`review-security.md`, "Dependency
Status"); `replay_one_law.py`'s Lua-interpreter shellout is an existing requirement, invoked by
argument list, not through a shell.

## Scope & Correctness

**Implementation matches `plans/flight-law-one-law/plan.md`.** Section 1.28 (Stage 8, amendment
17) is the removal plan; Reviewer's call-graph verification (every "goes" function has no
surviving production call site; every "stays" function is confirmed live) and the limit-removal
grep (four sites, all four drop the three limits together) both confirm the build matches the
plan exactly. No required fixes outstanding anywhere in the review chain — `review-stage8.md`:
"Required Fixes: None."; `review-performance.md` and `review-security.md`: both APPROVED, no
required fixes.

**No unplanned scope added.** The one optional refinement left on file at Stage 8 (a stale,
unread `rotor_rpm_floor_pct`/`vrs_tight_ias_kmh` pair in a toy-plant fixture's comment) is
cosmetic and explicitly not a blocker; not acted on here, consistent with the Reviewer's own call.

**No invariant violated.** "Sane values, always" — Security and Performance both confirm no new
externally-parsed float and no new non-finite case; `"no_law"` is a fixed string. Module
independence — no new cross-subproject import; the HTTP/JSON seam is unchanged.

**All new/modified files staged.** `git status --porcelain` is clean after this session's commits
(see below); nothing untracked.

## Testing

Core logic covered: the bench gate (`test_flight_control_one_law_gate.py`) drives the real frame
loop end-to-end and is proven non-vacuous by mutation (perturbing `one_law.t_stop_s` by 10% moves
the digest); the 19 reclassified frame-guard tests are backed by an actual mutation harness, not
assertion-by-description (both confirmed by Reviewer's own reading, re-confirmed here by reading
the same test files). No existing test broken: the full suites above are green modulo the
pre-existing flake and the two pre-existing unrelated ruff items.

## Accepted-items ledger

`.claude/scripts/accepted-items-ledger.sh plans/flight-law-one-law` cannot run mechanically here:
this plan logs its builds in `implementation-stage{0,1,5,8}.md`, not a single `implementation.md`,
so the script reports "no implementation.md -- every accepted item is unaccounted for" even though
every item below is in fact accounted for in the stage logs. Checked by hand instead, against the
ledger's own list of `**U<n>` ids inside "Decisions Requiring User Input" with an `**Answered`
line (`U63 U64 U65 U66 U67 U68 U69 U70 U71 U75 U90 U94 U95 U96 U97 U103`), plus the amendment-17
decisions the ledger's heading-matcher does not reach (`U115-U118`, embedded as bold text inside
section "1. The law's form" rather than under a "Decisions Requiring User Input" heading):

| Item | Status |
|---|---|
| U63-U70 (two laws/flag seam, nose/bank limits, measurement flight first) | Built — Stage 0/1, named throughout `implementation-stage0.md`/`implementation-stage1.md`; all superseded by the Stage 8 removal in the expected way (the flag seam itself is what Stage 8 deletes) |
| U71 (today's law, `flight_control.lua`, `flight_desired.lua` untouched through Stage 1) | Built — confirmed by the pinned digest at each Stage 1 commit |
| U75 (engine factor checked on the bench only, not flown) | Built as answered — bench-only by design, named in `implementation-stage1.md:302` |
| U90/U91 (speed given for ground, 100 km/h floor) | Built — `implementation-stage1.md:1442-1474`, re-answered twice, final value traced to the profile comment |
| U94 (readings that stand still) | **Deferred, by the user's own words the same day** — "parked... this is probably a Windows thing Player needs to handle, not Petrovich" (`implementation-stage1.md:1643`); not built, correctly so |
| U95-U97 (performance ceiling, nose/ball in a climb, parked flight modes) | Built — `implementation-stage1.md:1529-1704` |
| U103 (speed callout on a take above 280 km/h) | Built — D13-3 and test (cj), `implementation-stage1.md:2081` |
| **U115** (is card 14 the short card) | **Deferred, explicitly, by the user** — "skip completely. I will fly test and come back with observations" (plan.md line ~8160). No card 14 flown; carried as `#needs-flight` on the BL-B154 entry |
| **U116** (remove the three now-dead body-layer tuning values) | Built — `MAX_ACCEL_MPS2`, `ROTOR_RPM_FLOOR_PCT`, `VRS_TIGHT_IAS_KMH` confirmed absent from `body-layer/config/defaults.toml` and `body-layer/src/tuning.py` by direct grep this session |
| **U117** (keep the one law's stage on/off switches) | Deferred to a new backlog item, as answered — `[[BL-B162]]` filed 2026-12-15, confirmed on file |
| **U118** (diagrams 23-25 are the design) | Answered yes; no action needed |

Every accepted item is either built (with its commit/log location) or deferred to a named place
(`[[BL-B162]]`, `#needs-flight`, "parked, user's own words"). None is unaccounted for.

## Documentation

**Reviewer findings addressed.** Zero required fixes remain anywhere in the review chain for
Stages 0-8, performance, or security (all re-confirmed clean this session, not taken on report).

**Merge-time documentation steps (plan 1.28 (7)), done this session:**
- `plans/flight-lift-vector/plan.md`: `Decision REVISED` pointers added for U60 ("BL-B150 — fast
  breaks" section) and "Stage 2 seam (SAU), not built" — both now point at `[[BL-B154]]` Stage 8
  (the subject law is deleted) and, for the SAU, at the one law's own Stage 6a (same question,
  not yet triggered). The simple-break section already carried its own Stage 8 closing note
  (written at Stage 8 build time, re-read and confirmed accurate here, not re-written).
- `aircraft-layer/ROADMAP/AC-B17.md` — re-read and noted: `law_update`'s subject is deleted; the
  same shallow-copy shape now lives in `flight_law_one.lua`'s `M.update`, independently measured
  negligible by Performance Review. MONITOR carries forward on the new subject.
- `aircraft-layer/ROADMAP/AC-B24.md` — re-read and noted: the specific case (today's law's
  unguarded `u_c_rate` through `law_clamp`) is gone with `law_update`; `law_clamp` itself stays
  with its other unguarded callers (confirmed 5 remaining call sites by grep); the one law uses
  its own finite-checked clamp instead (cites AC-B24 in its own file comment).
- `body-layer/ROADMAP/BL-B149.md` — re-read and noted: the named function (`law_terrain_w_floor`)
  is deleted; whether the one law's own, different ground line reproduces the same small-step
  reaction is explicitly left unconfirmed, not assumed fixed or assumed to reproduce.
- `body-layer/ROADMAP/BL-B152.md` — re-read and noted: unaffected; the take-time reads it names
  are shared frame code, untouched by the removal.
- `body-layer/ROADMAP/BL-B144.md` — noted unblocked at this merge (the queue items ahead of it are
  done; no second law left to teach the hover goals to); still waiting on its own unanswered
  goal-check questions.
- `[[BL-B150]]` and `[[BL-B146]]` already carried their own Stage 8 closing notes (written at
  build time) — re-read and confirmed accurate, no further edit needed.
- `body-layer/ROADMAP/BL-B154.md` — marked `[x]` / `#status/done` with `#needs-flight` (one line:
  the user flies the merged law on `main` and brings observations, per U115).
- Root `ROADMAP.md`'s Body Layer row — updated: last milestone done is now BL-B154 Stage 8
  (2026-12-15), next is WM-M11 Stage 5 then `[[BL-B144]]` (now unblocked) then `[[BL-B162]]`.

**Non-obvious behaviour explained.** `aircraft-layer/CLAUDE.md`'s seam paragraph already carries
the Stage 8 rewrite (confirmed on file, not re-written here) — it says plainly that "today's law"
is removed and names the sole surviving module.

**One item flagged to the user, not a DoD blocker (review-stage8.md, Optional Refinements):** the
one law's vortex-ring taper runs over 0-50 km/h, not the 2026-11-29 stated intent (4 m/s to 25
km/h, 2 m/s 0-25 km/h) that today's law flew exactly. The one law is *more* conservative between
25-50 km/h, not less, so it is not a "sane values" violation — but before this merge it only
applied above `min_take_ias_kmh` or behind the flag; from this merge on it is the behaviour on
every flight, always. Pre-existing (the one law's own number, unchanged by Stage 8); worth a line
to the user, not a required fix.

## Security

`plans/flight-law-one-law/review-security.md` — **APPROVED**, no required fixes. Deep analysis
over the whole batch (Stages 0-8), one pass before merge per user direction. No secrets/LAN
addresses in tracked files (repo public since 2026-12-11), confirmed by the Security role's own
grep.

## Recurring-fix check

`python3 .claude/scripts/memory-search.py` for this review chain's one required fix (Stage 5
amendment 16: an implementation log claiming a trace field was built when it was not) returns no
match in any role's memory — not a recurring category (seen once, not 2+), so no process-debt
memory written. No other required fix was raised anywhere in this batch's review chain.

## Knowledge harvest

Two insights added to `notes/feedback-control-law-design.md` (checked against the index first,
no duplicate): the bit-for-bit behavioural digest as the guard a multi-commit removal needs beyond
per-commit unit tests, and the Lua-locals-ceiling relief coming from a planned deletion rather
than a structural split. No new topic file needed.

## Acceptance testing

**PENDING (live)**, by the user's own direction (U115, 2026-12-15): *"skip completely. I will fly
test and come back with observations."* No test card is published for this merge — the user
explicitly declined the structured card and will bring free-form observations instead, which (per
root `CLAUDE.md`'s "Flight feedback is captured, then explored, then planned") get written to
`docs/acceptance/` and explored before any fix is planned. `#needs-flight` carries on the BL-B154
roadmap entry, naming `main` as the branch to fly (post-merge).

**What this merge's fixtures structurally cannot reach** (the acceptance boundary, stated up
front): every bench/toy-plant test proves the frame and the law's own arithmetic against a toy
plant with no real rotor/airframe coupling; it cannot show whether the one law flies acceptably at
the stick, whether DCS's real torque/pitch coupling behaves as the toy plant assumes, or whether
the vortex-ring taper flagged above is noticeable in practice. Cards 1-13 already flew most of the
one law's behaviour in DCS; what remains genuinely unflown is exactly the removal itself (does
nothing jump at a take with no flag file, is the refusal path for "no law to fly" sane) and the
two rows card 14 would have flown (the AI-wheel unpark mid-turn; a hover landing/take-off reading)
— both named in the plan as not flown on this law by any prior card.

## Checks run, summary

- `aircraft-layer`: ruff format/check clean, mypy --strict clean, `fast-tests.sh --full`: 2107
  passed, 16 xfailed.
- `body-layer`: ruff format/check clean, mypy --strict clean, `fast-tests.sh --full` (3 runs):
  4379-4380 passed, 4 xfailed each time; every failure isolated to the pre-existing
  `test_mission_reading_client.py` parallel-load flake (file byte-identical to `main`), confirmed
  by serial re-run.
- `git status --porcelain` on this worktree: clean after this session's commits (confirmed below).

## Milestone Completion question

Does BL-B154's completion change what the next milestone should be, or invalidate a downstream
assumption? **Yes, in the queue, not in direction.** It unblocks `[[BL-B144]]` (mode-1 hover
commands — there is no longer a second law to teach the hover goals to) and relieves
`[[BL-B151]]`'s trigger (182→134 of 200 locals; 56 locals of headroom before the 190 trigger,
noted on the item, left open for the next call). It files one new backlog item (`[[BL-B162]]`,
U117) rather than invalidating anything already built.
