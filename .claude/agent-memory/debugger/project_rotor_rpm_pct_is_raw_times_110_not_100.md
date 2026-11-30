---
name: rotor-rpm-pct-is-raw-times-110-not-100
description: aircraft-layer rot42/rot845 trace fields are the raw DCS arg (0-1ish); rotor_rpm_pct = raw * 110.0, not raw * 100 -- don't eyeball the trace column as a percentage directly.
metadata:
  type: project
---

In `aircraft-layer/dcs-export/Petrobrain/flight_control.lua`, the flight-trace columns `rot42`/
`rot845` are the raw `GetDevice(0):get_argument_value(42)` reading (`ROTOR_RPM_ARG_PILOT`), NOT
already a percentage. The conversion is `raw * ROTOR_RPM_ARG_SCALE_MAX_PCT` where
`ROTOR_RPM_ARG_SCALE_MAX_PCT = 110.0` (calibration unconfirmed as of 2026-11-25, "owed by the
next flight" per the code's own comment) -- not `*100`. A trace value of `rot42=0.8736` is
`measured.rotor_rpm_pct ≈ 96.1`, not 87.36. Multiplying by 100 instead of 110 made it look like
the rotor-RPM-warning guard (`rotor_rpm_warning_pct = 88.0`) was active when it wasn't, during
`debug-2026-11-30-vertical.md`'s investigation -- caught by checking the actual logged `u_c_rate`
against what the guard would force, which didn't match.

Same caution likely applies to `eng40`/`eng41`/`eng838`/`eng839` (engine RPM args) -- check
`ENGINE_RPM_ARG_SCALE_MAX_PCT`-equivalent before eyeballing those as percentages too.
