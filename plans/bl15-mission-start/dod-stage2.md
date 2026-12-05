# Definition of Done: BL-15 Stage 2 (mission start → "briefing ready")

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
named here (the `.miz`, the Mission Interpreter, "briefing ready", simulated missions) concerns
the simulated Mi-24P and its AI crewmate Petrovich; nothing here controls real hardware.

**Scope: `feature/bl15-stage2-mi-autostart`, tip `ddc661754948bd783cc48c8e9b390e60735f2da8`.**
This verdict is scoped to that exact commit. Branch base check: `HEAD` (`22c25dd3`, the DoD
worktree's own prior tip) is a strict ancestor of `ddc66175`; `git merge --ff-only ddc66175` was
run in the sibling worktree `/Users/sg/Code/DCS-petrobrain-bl15-mi`, which was already sitting
exactly at `ddc66175`, clean — no merge was actually needed there, confirmed by `git rev-parse
HEAD` before touching anything. All DoD work below (checks, doc fixes, roadmap, notes) was done
in that worktree, on top of `ddc66175`, and will be committed there.

## Verdict: PASSED

## 1. Full checks, per touched subproject

Touched code subprojects (from `git diff --name-only 050ed4f7..ddc66175`, cross-checked against
`.claude/scripts/subprojects.sh --code`): aircraft-layer, body-layer, mission-interpreter,
world-model, launcher. (`run-scripts/` and `.claude/`/`docs/`/`plans/` are also touched but carry
no own lint/type/test commands.)

| Subproject | ruff format --check | ruff check | mypy --strict | full tests |
|---|---|---|---|---|
| aircraft-layer | pass (100 files) | pass | pass (32 files) | **1872 passed, 2 xfailed** |
| body-layer | pass (247 files) | pass | pass (101 files) | **4050 passed, 4 xfailed** |
| mission-interpreter | pass (57 files) | pass | pass (38 files) | **161 passed, 3 skipped** |
| world-model | pass (121 files) | pass | pass (73 files) | **599 passed, 3 skipped** |
| launcher | pass (11 files) | pass | pass (7 files) | **9 passed** |

Full suites run via `.claude/scripts/fast-tests.sh --full <subproject>` (pytest-xdist, parallel),
except launcher (no `tests/` arg needed for `fast-tests.sh`'s own dir check — ran its 9 tests
directly with `.venv/bin/pytest launcher/tests -q`). **launcher had no `.venv` anywhere on this
machine** (checked both the main checkout and every other worktree) — built fresh per
`launcher/CLAUDE.md`'s own "Reinstall the venv" recipe (`ruff==0.16.6`, `mypy==2.3.1`,
`pytest==9.1.1`, `pytest-xdist`); its `pyproject.toml` declares zero runtime dependencies, so this
is a complete, representative run, not a partial one. **This worktree (`DCS-petrobrain-bl15-mi`)
had no `.venv` for the other four subprojects either** — symlinked each to the main checkout's own
`.venv` for the duration of the checks (per this task's own instruction to use the main checkout's
venv with the worktree's subproject as CWD), then removed the symlinks afterward; `git status` in
that worktree shows no `.venv` entries.

`body-layer`'s full run logs ~50 `background brain reply poll failed (retrying)` lines — expected
noise from a scenario test exercising the retry path, not a failure; the run ended `4050 passed, 4
xfailed, exit 0`.

`cd body-layer && .venv/bin/python tools/check_rules.py`: `ok: 2 rule file(s) checked` (one
pre-existing warning, unrelated: `audio-adapter`'s own `.venv` is not built on this machine, so its
rule wording is not checked — same warning every prior pass on this plan reported).

No unhandled errors/panics, no debug prints, no TODOs introduced by this feature (checked by
reading the diff during the docs pass below and by the Reviewer/Security passes already on file).

## 2. Scope & correctness

- Implementation matches `plans/bl15-mission-start/plan-stage2.md`'s Stages 1–6, including both
  amendments (Stage 0 probe results; "option A" for a pre-start-kind failure). Reviewer confirmed
  this across three batches (`review-stage2-stages1-3.md`, `review-stage2-stage4.md`,
  `review-stage2-stages5-6.md`), all **APPROVED** after required-fix loops (an `isfinite` boundary
  check on route points in Stages 1–3; an unguarded decompression-exception path in Stage 4).
- No invariants violated — DCS-authoritative route/start-kind, no-omniscience filtering through
  `interpret(...)`'s existing front door, read-only DCS access, module independence (HTTP/JSON
  seams only), third-party missions kept outside the repo (`--readings-dir` defaults outside git) —
  all confirmed in Security's deep analysis (below) and the Reviewer passes.
- `git status --porcelain` in the feature worktree is clean after this DoD's own additions are
  committed (see §7).

### Accepted-items ledger (U1–U5)

`.claude/scripts/accepted-items-ledger.sh plans/bl15-mission-start` reports nothing mechanically
(it only reads `plan.md`/`implementation.md`, and this stage's files are `plan-stage2.md`/
`implementation-stage2.md`), so checked by hand against `implementation-stage2.md`:

- **U1** (reuse key) — mentioned and built (`mission_key.py`; the REVISED split, content from the
  temp copy, key from the original, is implemented in the collector per Stage 4 and in the
  service's `PUT` handler per Stage 2).
- **U2** (cold-start from the file's start type) — mentioned and built (`route_read.py`'s
  start-kind table).
- **U3** (MI service in its own terminal tab) — mentioned and built (`run-mission-interpreter.sh`,
  `service/__main__.py`'s stdin-console design, deliberately absent from `launcher/services.py`).
- **U4** (`remove --mission-understanding`) — mentioned, and its own history is instructive: the
  first implementation pass did **not** remove the flag (caught by Reviewer, `implementation-
  stage2.md` "Fix 1"), fixed and re-reviewed, final state confirmed removed (`body.py` has no
  `--mission-understanding` argument; `mission_phase` now comes from the per-mission route/reading
  path per Stages 5–6).
- **U5** ("whole `.miz` travels intact... nothing extracts/sends images onward yet") — **not named
  by id anywhere in `implementation-stage2.md`**, which is exactly the gap class the ledger exists
  to catch (BR-2's U4, 2026-11-13 retro). Verified built by hand: `service/store.py` stores the
  whole received `.miz` bytes (`save_miz`/`load_miz`/`miz_path`) alongside the compact/full
  readings, and a repo-wide grep (`grep -rn image mission-interpreter/src/service/
  body-layer/src/mission_reading_client.py`) found no image-extraction or image-sending code
  anywhere in the new seam. U5 is **built**, not deferred — flagging the missing mention so the
  pattern is visible rather than silently passing on "mentioned elsewhere in the plan."

## 3. Testing

Reviewer confirmed test coverage per stage (counterfactual/mutation runs on the `isfinite` and
decompression-exception fixes specifically — guard removed, tests re-run, failed for the claimed
reason, guard restored). No existing tests were broken (full suites above are clean; body-layer's
4 xfailed and aircraft-layer's 2 xfailed are pre-existing, not new). Performance Reviewer and
Security both re-ran the full check set independently and got the same counts.

## 4. Documentation — three real gaps found and fixed in this pass

Checked against Stage 7's own list (`RUN.md`s, `CLAUDE.md`s, `WORKFLOW.md`, command map):

- **`aircraft-layer/CLAUDE.md` + `WORKFLOW.md`**: current. Both the datagram's two new fields and
  the `GET /mission_start/miz` endpoint (400/404/409 cases) are documented, including the
  redeploy-after-pull note for the Hook script.
- **`world-model/CLAUDE.md`**: current. The `--world-model-dir` multi-theatre mode and its guards
  are documented under "World-model seam."
- **`mission-interpreter/RUN.md`**: **stale/incomplete, fixed.** The CLI's `--theatre` removal was
  already described in prose, but the Options table still listed `--theatre` as a required flag,
  and the entire new MI **service** (`python -m service`, port 7802, its five routes, the
  stdin-console question flow) had no section at all — a reader following this file to run Stage
  2 would not find out the service exists. Added a "3b. The MI service" section and removed the
  stale table row.
- **`body-layer/CLAUDE.md` + `RUN.md`**: **incomplete, fixed.** Both already documented the removal
  of `--mission-understanding` (U4), but neither mentioned the new `--mission-interpreter-url` flag,
  `MissionInterpreterClient`, or `belief/briefing.py`'s `BriefingState` at all — the one flag that
  actually turns Stage 2 on from body-layer's side was undocumented. Added to the `RUN.md` Options
  table and to `CLAUDE.md`'s mission-phase paragraph.

All four fixes above are committed with this report (markdown only, no code changed).

**`/command-map` is owed, not run here** (main loop's job, per this task's own instruction): the
new `config/rules/briefing.lua` rule adds spoken phrasings ("briefing" / "ready for briefing" /
"do briefing") that are not yet on the published voice-command map.

## 5. Roadmap entry — `body-layer/ROADMAP/BL-15.md`

Added a "Stage 2 built, DoD-passed, 2026-12-05 `#needs-flight`" section: what was built, the check
counts, Reviewer/Performance/Security verdicts, the U5 ledger note, and the docs gaps fixed at this
stage. Tagged `#needs-flight` (Windows is off, 2026-12-05 — no live sortie yet; a card follows,
named for `main` per the batch-testing direction). Also updated root `ROADMAP.md`'s Body Layer and
Mission Interpreter rows (last-milestone-done date, `#needs-flight` note on both).

**Milestone-completion question** (one line, per root `CLAUDE.md`): No — this does not change what
the next milestone should be or invalidate a downstream assumption. It delivers exactly what
`BL-B143` (waypoints) and the walk-through explore were already waiting on, and leaves the
walk-through itself (decision 3, still deferred) and the images task (U5's "nothing extracts
onward yet") as the next things it unblocks — unchanged from the plan's own "Second-order effect."

## 6. Unblock condition executed

No deferred item in this stage carries a stated clearing condition to run mechanically (the only
open items are the live sortie, which genuinely needs Windows/DCS and cannot be run from here, and
the walk-through/images follow-ons, which are future work, not accepted debt on this branch). The
one thing that *could* have been checked mechanically — the accepted-items ledger script — was run
and its "nothing to check" result was itself verified by hand (§2), rather than taken at face value.

## 7. Notes harvested

`notes/mission-start-and-reset-patterns-bl-15.md` (existing topic, exact fit — no new topic file
needed): two new bullets —

- DCS's temp-copy re-serialisation (byte-identity cannot be assumed across a restart even for an
  unchanged mission; a cache key has to pick deliberately which file supplies content vs. which
  supplies the key).
- A security risk declined while code only ran offline needs re-judging, not re-citing, once that
  code gets a network-facing caller (`[[MI-B2]]`/`[[MI-B5]]`).

Also updated `.claude/agent-memory/dod/project_recurring_unguarded_nonfinite_float_before_
conversion.md` with a ninth instance (this feature's `route_read.py` finding) — see §8.

## 8. Recurring-fix pattern (process signal)

The Reviewer's one required fix in Stages 1–3 (missing `math.isfinite` on route `x`/`y` before
building `CompactRoutePoint`) is the **ninth** instance of this project's recurring
unguarded-nonfinite-float-before-conversion category (`.claude/agent-memory/dod/project_
recurring_unguarded_nonfinite_float_before_conversion.md`, now updated). One encouraging signal
this time: it was caught at **Reviewer**, one role earlier than most of the prior eight (which
were mostly caught at Security or DoD), and the plan's own "Boundary values" section already
*specified* the fix shape before Implementer wrote the code — the first instance where the
category's remedy was stated in the plan ahead of the finding, not only after. Still recurring at
nine instances across eight sessions; this is the ongoing process-debt signal this memory already
tracks, not a new one — restating it here per DoD's own "execute what a check already knows"
practice rather than treating a lower-severity catch as the category resolving itself.

## Checks summary

- aircraft-layer: ruff format/check pass, mypy --strict pass (32 files), 1872 passed + 2 xfailed
- body-layer: ruff format/check pass, mypy --strict pass (101 files), 4050 passed + 4 xfailed,
  `check_rules.py` clean
- mission-interpreter: ruff format/check pass, mypy --strict pass (38 files), 161 passed + 3 skipped
- world-model: ruff format/check pass, mypy --strict pass (73 files), 599 passed + 3 skipped
- launcher: ruff format/check pass, mypy --strict pass (7 files), 9 passed (fresh venv built)
- `git status --porcelain`: clean (after this DoD's own commit)
