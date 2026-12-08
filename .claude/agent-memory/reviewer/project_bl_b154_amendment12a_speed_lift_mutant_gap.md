---
name: bl-b154-amendment12a-speed-lift-mutant-gap
description: BL-B154 12a's speed_lift "ask at commanded speed, not flown" property had no test; caught by reading the implementer's own counterfactual run, required a fix before card 10
metadata:
  type: project
---

Amendment 12a (`flight_law_one.lua` `M.speed_lift`, D12-10) reads the ground's climb need (`ask`) at
the *commanded* speed, never the speed actually flown — the plan states this in words as why the
mechanism "cannot feed itself... and cannot hunt" (climb need grows with speed, so reading from the
flown speed the lift itself is raising would be a feedback loop).

The implementer ran a counterfactual (ask read from flown speed instead of commanded) as part of
"Counterfactuals run on scratch copies of the law" and disclosed, correctly and honestly, that it
stayed green on every existing test for the amendment (bz, bx, cd, the trace test). Nobody had written
a test that would fail under that mutation.

**Why: 2026-12-08 Reviewer required a test for this before approving.** The property is explicitly
load-bearing (named as the reason the design avoids hunting) and safety-relevant (a self-feeding lift
in a flight-control law). A disclosed mutant surviving on a property the design's own prose calls
out as a guarantee is exactly the "verify by mutation" standing rule's target — reviewer.md's rule
is not only for guard/enumerated sets, it applies to any explicitly-stated invariant with no test.

**How to apply:** when an implementer's build notes include a "ran a counterfactual, it stayed green,
no test pins that choice" disclosure (this project's implementer.md asks for exactly this
transparency), do not treat the honesty as covering the gap. Read what the counterfactual changed
against the plan's own stated reason for the mechanism; if the plan's prose claims a property (cannot
hunt, cannot feed itself, cannot invert) and no test defends it, that is a required fix, not an
optional refinement — however small the actual code change that would pin it.

See also [[project_bl_b154_amendment10_ground_perf_and_trim_gap_approved]] and the general standing
rule in reviewer.md, "Verify by mutation, per entry, not per set."
