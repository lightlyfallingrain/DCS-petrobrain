# DoD: BL-B150 — simple break (2026-12-03/04)

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its
controls and its flight law are simulated game systems; nothing here touches real hardware.

**Scoped to tip `d3556a7d`** (branch `fix/bl-b150-fast-break`, fast-forwarded cleanly from `main`
`e12916cd`, a strict ancestor, clean tree before the merge). This verdict is a statement about
that one commit, not about the branch generally — if the branch moves again, re-run this DoD.

Scope: `git diff a3f96922..d3556a7d -- aircraft-layer body-layer` (14 files, +852/−2304) and its
docs. `a3f96922` is already after `aircraft-layer` main's Stage 1 merge and after Stage 2 was
built, reviewed by a plan check, and taken back out on the user's word — so this diff is a
removal-only change against Stage 1, not against Stage 2.

## Code Quality

All checks run myself, in the foreground, against the merged tip — not taken from the
implementer's, Reviewer's or Performance Reviewer's numbers, though every figure below matches
theirs exactly.

| subproject | check | result |
|---|---|---|
| aircraft-layer | `ruff format --check src tests` | 93 files already formatted |
| aircraft-layer | `ruff check src tests` | All checks passed |
| aircraft-layer | `cd aircraft-layer && mypy src` | Success, 29 files |
| aircraft-layer | `luac5.1 -p` on both changed Lua files | clean |
| aircraft-layer | `pytest tests -q -n auto` (full suite) | **1811 passed, 2 xfailed** |
| aircraft-layer | `--runxfail` on the one strict xfail | fails exactly as marked: `47.305783814473 >= 47.5` → `AssertionError`, the "0.19 m through the 47.5 m line" the marker names |
| body-layer | `ruff format --check src tests` | 241 files already formatted |
| body-layer | `ruff check src tests` | All checks passed |
| body-layer | `cd body-layer && mypy src` | Success, 98 files |
| body-layer | `pytest tests -q -n auto` (full suite) | **3983 passed, 4 xfailed** (151.98s) |
| body-layer | `pytest tests/test_tuning_defaults_toml.py` | 1 passed — regenerated `defaults.toml` not stale |

No debug output, no unhandled errors/panics in a data path, no TODO left by this diff (the
Reviewer's full-read and the Security pass both grepped for the removed identifiers and found
none outside dated/historical prose; re-confirmed myself below).

**Stage 2 leftover check** (explicitly asked of this DoD): `grep` for
`nose_up_rate_free_deg_s|break_entry_|break_s_turn_peak|break_release|break_floor|U60|stage2` over
both changed Lua files and both subprojects' Python returned nothing from Stage 2's own mechanism
— the only hits were `cbtm_break_entry_heading_deg` (mode 2's unrelated CBTM state, pre-existing,
matched only on the `break_entry_` substring) and one dated historical comment in
`belief/flight_control.py` naming the superseded `break_floor_agl_m` clamp. Nothing of Stage 2
survives in the merged code.

## Scope & Correctness

- Implementation matches `plan.md`'s "BL-B150 — simple break (2026-12-03)" section exactly — the
  Reviewer's full item-by-item removal-list check (every row gone, nothing off-list removed) and
  the Security pass's independent confirmation both hold at the merged tip; re-grepped the removed
  identifiers myself above.
- No unplanned scope added: the one new constant (`break_speed_goal_kmh = 200`) is named in the
  plan itself, sourced to the user's own words, checked against the tuning-mechanism rule
  (correctly left as a bare Lua profile constant — body-layer's loader doesn't exist outside
  body-layer).
- No CLAUDE.md invariant violated: "sane values, always" is upheld at the new boundary
  (`law_break_goal`'s finite guard, Security's own finding); aircraft-limits-before-protective-
  before-routine ranking is untouched (removal of a rank-3 mechanism only); no DCS write path, no
  provenance/coordinate concern (out of scope for this diff).
- All new/modified files staged — confirmed via `git status --porcelain` below.

## Testing

Core logic covered: the new test file (36 tests) exercises every branch of `law_break_goal`, the
write-back/stamp-sync, the "bank gives first" ordering, the 250 km/h collective-raise pin, and the
after-break goal persistence (U62). Removed/rewritten/kept test triage checked against the actual
diff by the Reviewer, spot-verified on the three largest items. No existing test broken — full
suite green both subprojects, matching the implementation note's own figures exactly, independent
re-run.

## Documentation

- **Reviewer findings**: APPROVED, no required fixes. One optional refinement taken before this
  DoD — a descending-entry card row (3a) was added at review, 2026-12-04. The other two optional
  refinements (the pre-existing `lever` naming in untouched code, the Lua local-count re-count)
  are correctly left as noted-not-blocking; I independently re-measured the Lua local counts below
  rather than leave that one unverified by anyone.
- **Accepted-items ledger** (`.claude/scripts/accepted-items-ledger.sh plans/flight-lift-vector`):
  mechanically checks only the *first* "Decisions Requiring User Input" section in `plan.md`
  (U1–U8), against `implementation.md`. All eight print as accounted for (built, or found
  pre-existing in the file at the lines the script's own grep locates) — this was already
  established and documented at the Stage 1 DoD pass and is unchanged here. **By hand, for this
  stage's own decisions** (the mechanical check cannot see them, since they live in later
  "Decisions Requiring User Input" sections the script's `awk` never reaches):
  - **U62** — DECIDED: yes (*"U62 - yes. OK to build break."*). Built: the goals-stand behaviour
    is tested directly (`test_after_the_break_the_goals_stand`,
    `test_after_the_break_the_goals_stand_in_law_and_desired`) and confirmed by the Reviewer's own
    independent check.
  - **U60** — closed unanswered; its subject (the Stage 2 (a) amendment's nose-up stick limit) was
    withdrawn by the "step back" direction before an answer was needed. Documented in `plan.md`
    itself ("U60 is closed with the stage it belonged to").
  - **U61** — DECIDED: yes (*"U61 - ok to rewrite."*), for Stage 2's own test-aircraft rewrite.
    Built, then removed with the rest of Stage 2 on the user's word (`e464d050`) before this
    diff's own scope begins (`a3f96922`) — not a gap, since the mechanism it touched no longer
    exists to carry a stale answer.
- **Plan-aligner concerns**: three CONCERNS raised against the simple-break plan check, all three
  explicitly settled by the main loop before the build (`alignment.md`, "Settled by the main loop
  (2026-12-03), before the build") — the 0.8-band non-strictness and the missing low-250 card row
  were inside the message the user answered "OK to build break"; the `phi_scale` 0.3 floor against
  real ground is pre-existing on `main`, not touched by this plan, and its ~2% lift cost was
  computed and reported rather than silently left. The Reviewer independently re-checked these
  aren't silently different in the merged code from what was reported — confirmed.
- **Security**: APPROVED, no required fixes. `AC-B24` (pre-existing NaN gap on `u_c`, filed
  2026-12-03) is confirmed not introduced or worsened by this diff.
- **Performance**: APPROVED, no required changes. The Lua 5.1 200-local ceiling the Stage 1 pass
  flagged for re-check fell as the plan intended (`law_update` 162→147/200); independently
  re-measured with `luac5.1 -p -l -l` myself:

```
$ cd aircraft-layer && luac5.1 -p -l -l dcs-export/Petrobrain/flight_control.lua > /tmp/luadump.txt
$ grep -n "function <.*2841,3796" /tmp/luadump.txt   # law_update's own line range, from plan.md
5580:function <dcs-export/Petrobrain/flight_control.lua:2841,3796> (1326 instructions, 5304 bytes at 0x7c8ec0a500)
$ sed -n '5581p' /tmp/luadump.txt
5 params, 126 slots, 27 upvalues, 142 locals, 188 constants, 0 functions
$ sed -n '3p' /tmp/luadump.txt   # main chunk, line 3 of the dump
0+ params, 176 slots, 0 upvalues, 175 locals, 165 constants, 102 functions
```

  `law_update`: 5 params + 142 locals = **147/200**; main chunk: 0 params + 175 locals =
  **175/200** — both match the Performance Reviewer's and `BL-B151.md`'s own figures exactly,
  independently re-derived here from the actual bytecode dump, not taken on their word.
- Non-obvious behaviour: the descending-entry collective-raise rate (~1.8/s asked, ~0.56–0.74/s
  flown) is pre-existing ordinary-law behaviour, not introduced by this diff, independently
  reproduced by the Reviewer with their own driver and matching the implementation note's figures
  closely. Below Sortie 15's 1.1/s upset trigger at every speed tried. Disclosed in `plan.md`
  section 5 and covered by the new card row 3a.

## Security

`plans/flight-lift-vector/security-bl-b150-simple-break.md` — APPROVED, no required fixes. No
dependency change, no new network/file/exec surface, no secrets. The one wire-boundary touched
(`_FLIGHT_CONTROL_LIMITS_BOUNDS`) only lost a key it used to validate.

## The acceptance boundary — what this feature's fixtures structurally cannot reach

The Lua toy plant is a sanity model of helicopter dynamics, not a DCS match (`notes/`, "Toy plant
stays simple") — every number in this DoD (the 47.31 m floor line, the 0.3–0.8 /s collective
rates, the height-loss percentages) is a toy-plant figure, confirmed consistent with itself and
with the plan's own math, never a DCS measurement. The worked example this project names for
itself (the F10 vocabulary passing fixtures and then failing on two defects no fixture could see)
applies here in a specific, named way: the fixtures can prove the *law* does what the Lua code
says — bank eases before the acceleration, the collective raise stays under the pilot's own hand
rate, the three goals persist after the turn — but they cannot prove DCS's own rotor/aerodynamics
model responds to that same sequence of axis commands the way the toy plant assumes. Section 5 of
the plan says this about itself ("collective in a level bank was not flown, so this is an
estimate"); this DoD does not relieve that. The gap closes only when the card in `plan.md`
section 7 (rows 1–8, including the new row 3a) is actually flown.

## What is open (not failures)

1. **The strict xfail at 60 m/150 km/h**: 47.31 m against the 47.5 m floor line (0.19 m through
   it), inside the user's 10% floor tolerance (45 m), reported to the user as the plan's own
   finding, not a defect of this diff.
2. **Nothing is flown.** `#needs-flight` — the whole card (`plan.md` section 7, 8 rows) is
   unflown. The main loop publishes the card as an artifact separately; this DoD does not.

## The unblock condition for the open debt

There is no runnable command, script or query that clears `#needs-flight` here — the clearing
condition is a live DCS sortie, which this role cannot perform. Named plainly rather than left
implicit: the only thing that resolves this debt is the user flying `plan.md` section 7's card
rows on `main` after merge.

## Checks run — `git status --porcelain` (before this report's own files are staged)

```
(clean)
```

## Verdict

**PASSED.**

Review, Security and Performance Reviewer all APPROVED with no required fixes; every number in
their reports was independently re-run or re-derived here, not taken on their word, and matched
exactly. Both subprojects' full test suites are green (1811/2 xfailed, 3983/4 xfailed) at the
merged tip. The one strict xfail is honest. No Stage-2 code remains. All three plan-check concerns
were settled before the build, with reasoning, and re-checked here against the merged code. Two
things stay open and are not failures: the 47.31 m xfail (reported, inside tolerance) and the
whole card being unflown (`#needs-flight`). Merge trigger: this PASSED report.
