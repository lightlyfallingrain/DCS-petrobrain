---
name: project_sqlite_bind_limit_measured_on_dev_not_target
description: A fix's safety margin against a platform compile-time limit (SQLite bind-parameter count) was measured on dev machines (Mac, Linux/WSL), not the Windows box where body-layer actually runs in-process against world-model — check which machine a margin was measured on, not just that a margin exists.
metadata:
  type: project
---

Reviewed WM-M11 Stage 3's security fix (`bb8f21a4`, `find_place_by_name` 3-letter minimum query
length). The fix closes the specific 1-/2-character reproduction the security review found
(`sqlite3.OperationalError: too many SQL variables` from `features_by_ids`'s one-bind-per-id
query), by preventing the pathologically common short needle from ever reaching the SQL layer.
`plans/wm-m11-stage3/implementation.md` and `performance.md` document real measured worst-case
3-character match counts across all four theatres (up to 5,203) against a measured real bind
limit of 250,000–500,000 — an 8x+ margin, comfortably safe.

**The gap**: those measurements were taken "on this machine" (Mac) and "a second (this,
Linux/WSL) machine" — i.e. dev machines. `world-model/docs/CONVENTIONS.md` states DCS runs on a
separate Windows PC, and per root `CLAUDE.md`, body-layer imports world-model's `query` package
**in-process** (the one named exception to the HTTP-boundary rule) — so the SQLite engine that
actually executes `find_place_by_name` during a live sortie runs wherever body-layer runs, which
is the Windows box, not the Mac/Linux dev machines the margin was measured on. Python 3.11+'s
bundled SQLite almost certainly compiles the same `SQLITE_MAX_VARIABLE_NUMBER` default across
platforms (so the pre-3.32 "999" caveat the doc itself raises is not a live risk for a 3.11+
build), but this was reasoned, not measured, for the actual runtime target.

**Why this wasn't a required fix**: the measured margin is large (8x), the historical low-default
scenario is implausible given the project's own Python 3.11+ requirement, and the user explicitly
chose the 3-letter-floor remedy over chunking — so this is a documented, accepted residual risk,
not a missed defect. Flagged as an optional refinement in the review (verify or note the Windows
runtime's actual limit, since that's the process that would crash mid-flight, not an HTTP 500 on a
dev box).

**How to apply**: whenever a Reviewer finds a fix's safety claim resting on an empirically measured
platform constant (bind-parameter limits, buffer sizes, timer resolution, float precision), check
*which machine* the number was measured on against *which machine actually executes the code path
in production* — this project's split dev/runtime machines (and body-layer's in-process world-model
coupling specifically) make that mismatch easy to miss on a skim of "measured, not assumed" language,
which reads as fully resolved even when the measured machine isn't the runtime one.
