---
name: mi8-worked-table-vs-measured-geometry
description: when an implementer reports a real-mission measurement disagrees with a plan's worked table, judge the disagreement against the user's own stated rule, not the table — the table is often an architect's unverified illustration
metadata:
  type: project
---

MI-8 (`plans/mi-brief-prose/plan.md`, Stages 0-3, reviewed `ef5a80c4`): the implementer measured the
real CSAR mission's bytes and found the Su-33 CAP pair (orbiting 3.3 km from own route) reads
`relevant=True` under the four relevance tests exactly as written, while the plan's own worked table
claimed `False`. The implementer correctly refused to invent a fifth test to force a match and
reported it as an open discrepancy instead.

**How I judged it (worth repeating):** I did not treat the plan's table as authoritative evidence of
a defect. I re-derived the answer from the user's own verbatim words in `explore-notes.md`'s "Goal
check answers" (the one place this project treats as overriding) — "if something is operating
continuously overhead, that gets in" / "if they operate within the player bubble range... count them
in" — and checked whether the plan's *own Stage 3 test prose* (not its table) already implements
that rule. It does. So the table was very likely the architect's illustrative guess, written before
anyone measured the real geometry, not a second, narrower rule the implementation under-delivered on.
`True` was the correct answer; the plan's table was simply wrong.

**General lesson:** a plan's worked table is an architect's example, not a second specification. When
an implementer's measured reality disagrees with the table but matches the plan's own *written test*
and the user's own verbatim rule, the measured reality is very likely right and the table is stale —
confirm by tracing the test's prose and the user's own words independently of the table, don't let
the table's mere existence read as "the plan said X, the code does not-X." This is a geometry-
flavoured instance of [[feedback_verify_state_not_the_account_of_it]] applied to *judging an
implementer's own deviation report*, not just to verifying code against a plan.

See also [[project_mi8_relevance_base_proximity_gap]] (implementer memory, same feature) for the
companion case where the table's disagreement *was* a real gap (base-proximity leaking through) that
needed an actual guard, not just a reading correction — the two cases look identical on the surface
("measured bytes disagree with the table") and must be told apart by checking against the explore
notes' explicit rejections (e.g. "same base... no") vs. against its explicit affirmations (e.g.
"operating continuously overhead... gets in").
