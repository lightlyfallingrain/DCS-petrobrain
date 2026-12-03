---
name: a-limiter-is-silent-only-if-replayed
description: BL-16/BL-B150 flight law -- before a plan calls a new limiter "silent in flights that passed" or names its rate, replay its condition over the flown traces and convert asked rate to flown rate; state what the limiter is FOR and gate it on that (2026-12-03)
metadata:
  type: feedback
---

DCS World video game add-on. My BL-B150 Stage 2 (a) plan bounded the pitch loop's nose-up ask "in
all flight", called it silent in passed flights, and put it to the user (U56) as "a little
gentler". The build showed it acting in 4-9 % of routine flight, in a row the user had passed, and
cutting the stick that stops a falling nose. The amendment gates it on the thing it was for (the
lever raise being countered, read from Stage 1's `stick_lead`) and releases it while the nose falls.

**Why:** three errors, each one script away from being caught at plan time. (1) "Silent" was
reasoned, not replayed. (2) The number came from measured nose rates (calm 9, upset 13 deg/s) but
was applied to the ASKED rate; the nose does about 0.43 of what a P-on-rate loop asks. (3) The
bound was made general because general sounded safer, so a user decision was taken on a side effect.

**How to apply:** for any new limiter or guard in the law: write one sentence saying what it is
for; replay its condition over `docs/acceptance/logs-*` (root checkout) and report the share of
routine time and the passed rows it touches; say whether the figure is asked or flown; check what
it does when the motion is the opposite way (a falling nose, a lowering lever). A scratch build run
against the whole suite, then discarded, answers "which tests change" in minutes; do not tune on
the toy plant. Related: implementer's `clamped-p-error-is-not-a-rate-limit`.
