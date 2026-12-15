---
name: bl-b154-whole-plan-self-audited
description: BL-B154 one-flight-law plan (four amendments) traced ALIGNED on both the per-amendment and whole-plan checks — the architect's own section 8 traceability table and "pulls against an earlier decision" rows already did most of the whole-plan-check's job
metadata:
  type: project
---

DCS World video game add-on. BL-B154 (one flight law for mode 1) plan, four amendments (1, 1a, 2, 2a), checked
2026-12-04 against `plans/flight-law-one-law/alignment.md`'s OL1-OL22. Verdict both passes: ALIGNED.

**What made this trace unusually clean:** the architect pass itself carries a running "section 8" table (45 rows
across three amendments) asking of every mechanism "is this a rule with a threshold where he wants the law itself,
or an action with no lead where he wants an expectation?", plus a "where the answers pull against an earlier
decision" table at every amendment boundary (1.11, 1.12, section 3). Most of my per-amendment tracing only confirmed
what the plan already says of itself. **How to apply:** when a plan carries this kind of self-audit, read it first
— it is often the fastest way to the real open questions, and duplicating it from scratch wastes the pass.

**The one real whole-plan interaction, and the plan caught it itself:** amendment 2 made the collective's
emergency backstop (originally 0.8 /s, built to answer the sortie-15 fast-pitch-up) pace identically to an ordinary
height correction (0.2 /s, later 0.4 /s in amendment 2a). The user's words justifying the gradual pace were about
*normal-flight comfort* ("we're building for normal flight, hard manoeuvres are left for the player to fly"); the
backstop fires in the *abnormal* case. Amendment 2's own Risk list and amendment 2a's own finding both say so in
as many words ("the pace no longer shields sortie 15... prevention rests on the stick"). **How to apply:** a
whole-plan check should still surface this explicitly even when the plan discloses it — it is the single
highest-stakes case in the project, and "the plan already says so" is not the same as "the toy test has been run".
I added a question for the user rather than a blocking Finding.

**Checking "ground avoidance" and "control left" against their own names (the BL-16 retro's step 3), both passed:**
`a_need` takes real terrain/height state as input and is capped + rate-limited, never bypassing the aircraft-limit
rank — the opposite of BL-16's uncapped terrain branch. `left_i`'s "unwanted" term subtracts the law's own wanted
rate before measuring deviation, so flying a legitimate large manoeuvre that tracks its reference does not eat
"control left" — only a *deviation* from what was asked does. This looks on first read like "a protective
mechanism whose input includes a routine goal" (the retro's warning shape) but is not, because of that subtraction.
Verified against the architect's own replay (binds ≈0 % of five passed sorties), not just the formula.

**Withdrawn protection lines, checked for a gap, found none:** the engine-RPM spool line was replaced by an engine
factor inside the rotor-RPM line, and the plan computed the direct comparison ("Against today's rule, in numbers")
showing the new path is *more* restrictive at low engine RPM, disclosed as a Risk with its own flight test. The
rotor-RPM high-side (overspeed) line was withdrawn on the user's direct word ("not a problem in DCS simulation"),
not a planning gap. A withdrawal is only a Finding if the plan doesn't compare against what it replaces — here it
did, both times.

Related: [[project_bl16_design_batch_avoids_cause_a_shape]] (the same "does a new mechanism avoid the Cause A shape"
check, there for BL-16's own design batch).
