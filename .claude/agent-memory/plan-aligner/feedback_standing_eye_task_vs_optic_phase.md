---
name: standing-eye-task-vs-optic-phase
description: a standing eye/binocular task (scan_point, scan_area) does not mean the eyes keep working — with OBSERV on the optic phase cycle puts him in the sight, even a caged one; check decide() before tracing an "eyes continue" expectation as met
type: feedback
---

A standing gaze task only steers *where* the eyes look; `optic_policy.decide()` decides *whether*
he is on eyes/binoculars or in the 9K113. With `home_phase = SIGHTING` (after "observ on") he is
in the sight except for brief glance-aways — and before BL-B169's D10 that was so even while the
head was still caged (alignment, ~10–13 s), so he saw nothing through either.

**Why:** BL-B169 plan check, 2026-12-17: the first plan traced "eyes and binoculars keep working
the mark during alignment" (E4) as met because the scan task stood; reading `decide()` showed it
contradicted. Found by the check, not in flight.

**How to apply:** any expectation of the form "he keeps looking with X while Y" — find the phase
or optic selection that governs X in the Y state (`decide`, `_decide_sighting`, the glance-away
branch) and trace it, not the task that names the target.
