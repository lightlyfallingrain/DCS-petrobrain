# Lua scan goals

## Goal check

Goal Aligner reviewed `68866cd9d79a969cb4735e42b6b20a2b37866573`. **ALIGNED** for design.

The player should be able to direct a scan precisely and rule authors should be able to change its limits in Lua. The checked Python API and DCS Lua execute the search within crew and equipment capabilities.

### Accepted outcomes

[Scan feedback and U1](../../docs/acceptance/2026-12-31-scan-goals-feedback.md) establish these expectations.

- **E1.** Lua chooses the left and right limits for clock, left, right and ahead scans relative to the nose. Boresight uses the HUD’s horizontal and vertical limits. These goals turn with the aircraft.
- **E2.** Lua chooses compass limits for named world directions and numeric bearings. “Scan bearing 320” covers 305°–335° even after a turn. A 005° request covers 350° through north to 020°.
- **E3.** Lua chooses the ground point and scan radius for marks. Current mark and waypoint rules already resolve ground height and radius through the shared point scan.

### Evidence and inferred boundaries

- **E1–E2.** Current numeric speech rounds to a compass name and gaze resolves compass sectors into clock legs. Either rounding could defeat U1. Check actual attention and gaze, including participating optics, while heading changes. Infer precise numeric readback and confirmation for numeric scans. Preserve the wording and current coverage of other commands, including full arc and the eight named directions. Named scans currently use ±45° in attention. The ±22.5° compass look serves a separate request.
- **E1–E3.** Retain optic availability, sight reach, dwell, existing sight-specific sweep behavior where compatible with the goal, and normal perception limits. Preserve standing scans, replacement and cancellation, attack-run priority, ground restrictions, mark height checks and existing point and line scans. Preserve independent report and targeting commands. Optical calibration is outside this change.

## Plan check

Goal Aligner reviewed [the scan design](plan.md) at `e910886d89d6529b00a2d71b3183553adba9a507`. **ALIGNED** for implementation.

- **E1–E3, U1.** Lua supplies actual limits. The plan carries the exact numeric span through task attention, gaze and available optics as heading changes, with numeric confirmation and readback. The sweep remains subject to physical visibility and reach. Existing sight windows, HUD calibration, mark and waypoint behavior, scan precedence and cancellation are covered.
- **U2.** The user authorized retirement of superseded Lua bindings and dead Python wrappers once their callers migrate. The scan batch retains live shared execution, including the target-boresight path. Cleanup of other December 30–31 migrations follows separately.

No unresolved user decision. Next action is implementation and verification through the shipped speech and trigger paths.
