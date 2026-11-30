---
name: project-flight-control-pmeas-is-law-domain
description: In flight_control.lua, p_meas = SIGN * arg converges to the LAW/command domain, not the physical post-bias write domain -- derive this from learn_write_bias's own definition, never from plan prose, before comparing it against anything else.
metadata:
  type: project
---

**BL-16 `flight_control.lua`, 2026-11-30 (`debug-2026-11-30-s7.md`, sortie 7 defect 1).** A
"pedal-ceiling domain correction" (plan.md, 2026-11-28) asserted `p_meas = SIGN.pedals * arg`
("where the axis actually is") is measured AFTER the write bias -- i.e. the physical domain -- and
added `write_bias_pedals` a second time at two comparison sites. This was backwards.

**Why:** `learn_write_bias` *defines* `bias = written - p_meas`, where `written` is `fc_last_
command[axis]` -- itself `command_for`'s output, `law_domain(law_out)[axis] + bias`, i.e. the write
ALREADY carries the bias. Substituting: at convergence, `p_meas = written - bias = law_pedal`.
`p_meas` is therefore the SAME domain as `state.pedal_total` (law/pre-bias), never the physical
write. `fc_pedal_ceiling` (learnt from the same `p_meas`) is law-domain too. Anything compared
against it (margin reads, integrator clamps) needs NO bias term.

**How to apply:** in this module (and any future per-axis write-bias learner shaped like it), never
trust a plan's prose claim about which domain a learned/measured quantity lives in. Derive it
algebraically from the learner's own update rule (`bias = observed - measured`, or similar) and
substitute through to the write path. A one-line arithmetic check against a real sortie's logged
numbers (here: `arg * SIGN == state.pedal_total`, not `state.pedal_total + bias`) settles it in
under a minute and would have caught this before it shipped.

**Toy-plant tests for this exact mechanism are a trap once the domain is wrong**: they inherit the
same wrong assumption into their fixtures (`pedal_total = X` tuned only to clear a biased
threshold) and into the plant model itself (clamping `law_output + bias` instead of `law_output`),
so fixing the production code without re-deriving the test fixtures from scratch leaves the suite
internally consistent but still wrong. Re-derive "near the ceiling" fixtures from the real relation,
don't just nudge the old numbers.
