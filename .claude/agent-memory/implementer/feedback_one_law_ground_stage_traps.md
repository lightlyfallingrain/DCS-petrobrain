---
name: one-law-ground-stage-traps
description: BL-B154 amendment 9 (one flight law, ground ahead; DCS video game add-on) -- a plan formula that names a law variable by meaning can be the wrong variable (psi_s - psi is not the sideslip); an off switch defined as "the law as built, bit for bit" must also gate the stage's non-switch changes; a new measured field in the toy moves every bench case onto the new path; Lua `r[#r+1] = x or nil` shifts indices
metadata:
  type: feedback
---

Met building plan 1.19 (2026-12-07), each invisible from the plan text:

1. **Read the variable the plan's formula names, not its gloss.** D9-1 said turn the grid by "`psi_s - psi`,
   the sideslip the law already carries". In `flight_law_one.lua` that difference is `beta_off`, the sideslip
   *less the sideslip at rest*: about 0 at rest, so it would not turn the 7 deg at 150 km/h D9-1 exists for. Built
   with the measured sideslip and reported as a deviation. One grep of `step_steered` showed it.
2. **"Off = the law as built, bit for bit" covers the whole stage.** D9-7 (a clock change, not ground) moved three
   existing height cases; left unconditional, `ground_ahead = 0` could not have matched the recorded digest.
   Gate every change of the stage behind the switch, then prove it with
   [[off-switch-bit-identity-via-recorded-digest]] against the pre-stage commit.
3. **A field the toy hands over reaches every bench case.** Adding `v_g` to `T.measured` put all ~400 existing
   cases on the new path (sea-level frame) at once: the plan's "(bd) whole bench" happened by default, and "no
   result moves" had to be checked per case, on against off (`ground_ahead` 0), value by value.
4. **Lua: `r[#r + 1] = (tok ~= "n") and tonumber(tok) or nil`** does not grow the table on a nil, so every later
   value shifts down a slot. Use an explicit counter. Found only because a replay row past the recording's end
   read a ground of 950 m.
5. Worktree tooling: the guard refuses `cd X && git ...` and heredoc-to-file inside one command; a symlinked
   `.venv` shows as untracked (`.venv/` in `.gitignore` matches a directory, not a link). Stage files by name.

**Why:** 1 and 2 would have shipped a law that looked right and did nothing (1) or failed its own off-switch
promise (2); 3 is where coverage changes silently.
**How to apply:** for any further one-law stage, grep each variable a plan formula names; list every change of
the stage against the switch's stated meaning; diff the whole bench on/off when a toy field is added. Related:
[[one-law-toy-and-incremental-law-traps]], [[plan-criteria-vs-plan-bench-numbers]].
