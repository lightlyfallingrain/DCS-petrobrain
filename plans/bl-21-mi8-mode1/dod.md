# BL-21 stage 3, Mi-8 Mode 1 — DoD check

Role: DoD. Tested revision: `51239f4c6` (feature/bl-21-mi8-mode1), parent-of-divergence
`fd62dfaf7` (origin/main, verified equal). HEAD verified before work; worked read-only on that
commit. Since, three uncommitted worktree edits appeared (verified by `git diff HEAD`, not two as
described to me): `aircraft-layer/tests/test_flight_control_mi8_trim_reset_lua.py` (return type),
`plans/bl-21-mi8-mode1/plan.md` (top speed 250→220), and also
`plans/bl-21-mi8-mode1/implementation.md`'s Checks line — all three checked below.

## Verdict: PASSED

## Full checks (tested revision, in-worktree venvs)

- aircraft-layer 2740 collected, body-layer 5357, audio-adapter 1181: all green except the known
  intermittent `test_handle_datagram_exception_does_not_kill_receive_loop` (passed alone, 5.25s).
- ruff check / format --check: clean on every touched file, all three subprojects.
- mypy, exact commands and scope: `mypy src` in aircraft-layer — clean, 45 files, both before and
  after the edit. `mypy tests` in aircraft-layer — 131 errors/17 files on this worktree now
  (uncommitted fix applied) vs 67 errors/16 files on `origin/main`'s own checkout, reproduced by me
  both ways. The uncommitted fix to `test_flight_control_mi8_trim_reset_lua.py:27` (`str` →
  `str | None`) is confirmed effective: no error is attributed to that file checking it alone or as
  part of `mypy src tests`. I did not attribute the full 64-error gap to this one file — mypy's
  per-run error set shifts with which files are batched together (e.g. cross-file name-redefinition
  errors), so whole-`tests`-directory counts on the two revisions are not a clean apples-to-apples
  diff of this file's own impact; I checked only that this file's own error is gone, not that it
  explains all 64. `implementation.md`'s new wording ("67 on main, 64 new") matches my own rerun of
  both exactly — accurate as written, not "clean" anywhere I didn't run it myself.
- `generate_defaults.py`: `config/defaults.toml` already current, no diff.
- `git merge-tree` HEAD vs origin/main: no conflicts.
- Diff scanned for secrets/personal data/device paths/non-loopback addresses/raw logs: none.

## Decisions traced to code/tests

U1-U7, continuous-law-only, trim-estimate-only guard, "Petrovich never presses trim", hover-entry
alt-ref rule, faster hover start (Mi-8MT-only), Mi-24P BL-B187 filed separately and open, AC-9
untouched — all delivered and consistent; no stale mechanism remnants. The uncommitted
`plan.md` edit now correctly states the Mi-8's live top-speed bound (220, matching
`MAX_IAS_KMH_BY_TYPE`, review finding 2, `3d480190e`).

## Risk-review follow-up (as asked)

`b466127d8` only widened `gaining`'s condition fed to the already-reviewed `speed_row`
(unchanged); `ref_spd.v` is already used bare nearby and NaN-safe under `>`. Reviewer round 2
independently re-measured the result (bounded jolt, Mi-24P byte-identical). No new Performance &
Security pass needed.

## Open, non-blocking

- `AnyJoystickPTT` (audio-adapter, tagged BL-21) still undocumented in plan.md/alignment.md.
- Disclosure items (review.md): closed per the coordinator — told to the owner in plain words
  before the flight, who then said "install" and, after flying, "Everything good. Mi-8 flight is
  approved." I have not independently seen a transcript of that telling.

## Not checked

No live DCS flight by me. Sortie logs are private/uncommitted; trim-estimate accuracy numbers
rest on the authors' own replay.
