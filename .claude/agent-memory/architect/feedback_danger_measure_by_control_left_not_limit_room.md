---
name: danger-measure-by-control-left-not-limit-room
description: Flight law (DCS video game add-on) -- a "how close to losing it" measure built on room to an attitude limit binds in passed flights; one built on control travel left does not. And a pooled fit that fails at one speed must be re-run per file before the speed is called unusable (BL-B154, 2026-12-04)
metadata:
  type: feedback
---

DCS World video game add-on. Two things the BL-B154 architect pass got right only because it
replayed before writing.

**1. Define danger by control left, not by room to a limit.** The first measure tried for "most in
danger" was the angle needed to stop the nose divided by the angle left to the +-15 deg nose limit.
Replayed over eight sorties it exceeded 1 in 0.5-0.9 % of every flight the user had passed, because
today's nose target routinely sits at +-12 to 15 deg and the room is then 1-3 deg. The measure
adopted is control travel left after cancelling the present unwanted acceleration and stopping the
present unwanted rate in 1 s. It is 0.00 % under its hold threshold in five passed sorties and
fires 1.8 s before the flown cut in sortie 15.

**Why:** the user's wording was "how fast it is going wrong against how much control is left"
(confirmed 2026-12-04). A limit-room form answers a different question and inherits every overshoot
of the law it is replayed on.

**How to apply:** for any priority or backstop signal, write the candidate in ten lines of numpy
and replay it over `docs/acceptance/logs-*` (root checkout) before it goes in a plan. Report the
share of passed-flight time it binds, per sortie, and the moment it fires in the failure case.
Related: [[a-limiter-is-silent-only-if-replayed]].

**2. A pooled fit with R2 near 0 is a reason to look per file, not a finding.** The inventory called
300 km/h "not usable" (R2 0.01). One of four files had a few samples above 1000 deg/s2; the other
three fit like 250 km/h, and their median IAS was 273-276, not 300. A plan built on "the form fails
above 250" would have been wrong about the band the user cares about.

**How to apply:** when a regression fails in one condition, print it per file and with the top 2 %
trimmed, and print the real median of the binning variable, before writing the conclusion down.
Related: [[bl-b154-one-law-inventory-findings]].
