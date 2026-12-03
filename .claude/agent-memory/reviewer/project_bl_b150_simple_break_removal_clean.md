---
name: bl-b150-simple-break-removal-clean
description: BL-B150 simple-break removal (2026-12-03) reviewed clean -- removal-list grep, is_break two-site check, and an independent toy-plant probe all confirmed the plan was followed exactly; technique for re-deriving an implementer's own measured numbers without trusting their script.
metadata:
  type: project
---

Reviewed `fix/bl-b150-fast-break` tip `44d4e723` against `plan.md`'s "BL-B150 — simple break"
section: a near-total removal of break-only law machinery (its own floor, release fraction,
collective hold, one-way window, recovery bank ease) replaced by three ordinary goals
(`law_break_goal`) flown by the untouched ordinary law. `review-bl-b150-simple-break.md` has the
full record. Verdict: APPROVED, no required fixes — the one clean removal-plan review this window,
worth recording *why* it was clean rather than only that it was.

**What made this checkable rather than just plausible:**

1. **Grep every identifier the removal list names, across the whole repo, not just the diff.**
   The plan's section 3 names ~20 specific Lua locals/fields/constants and 2 Python
   constants/wire-keys to remove. One grep per group (`break_entry_*|break_s_turn_peak|...`,
   `break_max_height_loss_m|BREAK_MAX_HEIGHT_LOSS_M`) over `*.lua`/`*.py`/`*.toml` found zero
   survivors outside dated, superseded-not-deleted historical comments (correct per
   `docs/PROCESS.md`). This is cheap and catches exactly the failure mode `feedback_debug_
   reports_own_test_list_is_a_claim_not_evidence.md` warns about — a removal claimed complete that
   a file list makes look complete.
2. **When a plan says "is_break is read at exactly N sites," grep `is_break` and count.** Here N=2
   (heading shaper's break branch, two `law_bank_target_limit_deg` calls) — confirmed by one
   `grep -n`. Cheaper than reading the whole 1065-line diff to convince yourself nothing was
   missed, and catches a stray surviving conditional a diff read can skim past.
3. **Don't trust the implementer's own measured numbers for a finding beyond the plan's text —
   reproduce them with an independent driver.** The implementation note's finding 1 (a break
   called in a descent asks ~1.78/s of collective, far more than the level-turn analysis in plan
   section 5) is exactly the kind of claim [[feedback_closing_a_required_fix_needs_the_same_
   independence_as_finding_it]] says to re-derive, not re-read. Technique: import the test
   module directly (`sys.path.insert(0, ".../tests"); import test_flight_control_law as law`),
   write a short Lua driver string, call `law._s12_run(driver)` from a throwaway Python script in
   the scratchpad (never edit the repo's test files for this) using the subproject's own venv
   python (plain `python3` lacks `pytest`, which the test module imports at top level). My own
   setup (command a goal far off to get a genuine steady vertical rate, not an external disturbance
   fighting a level hold) reproduced the implementer's numbers within the same order of magnitude
   (asked 1.59-1.83/s vs their 1.78-1.83/s; flown 0.56-0.72/s vs their 0.55-0.73/s) and also
   independently confirmed the "this is ordinary 'level here' behaviour, not break-specific" half
   of the claim by running the same descent against a plain altitude command with no break at all.
   First attempt (perturbing with `P.extra_w` against a level-hold goal) gave numbers 10x too small
   — the setup matters: a forced disturbance the law is actively fighting is not the same scenario
   as a genuinely steady commanded descent.
4. **Force a strict `xfail` red with `--runxfail` before trusting it's honest.** One test in the
   new file (`test_a_break_at_60_m_stays_above_the_ordinary_floor_line[150.0]`) is `xfail(strict=
   True)` with a stated numeric reason ("47.31 m: 0.19 m through the 47.5 m line"). `pytest -k
   "150.0" --runxfail` reproduced exactly that assertion failure with that exact number — the
   marker is not papering over a different, unrelated failure.
5. **Checking a removed comment block for a durable line didn't find one lost** — the one dated
   user quote in the largest removed block (~150 lines, the old `break_floor`/`break_release`
   logic) survives in `body-layer/src/belief/flight_control.py`'s own `FLOOR_AGL_M` comment and the
   plan's own history section, not deleted. Matches [[feedback_check_the_premise_not_just_the_
   mechanism]]'s spirit: read what actually left, don't take "comments pruned" at face value.

**Why this is worth a memory even though nothing was found wrong**: per `reviewer.md`'s own
instruction, a memory of a catch confirms what already works — this window's checklist (removal-
list grep, is_break site-count grep, independent probe re-derivation, forced-xfail) each did their
job and are reusable verbatim on the next law-removal review (`[[BL-B154]]` is the next one, and
is explicitly a bigger, "one law for everything" rewrite of the same module).
