---
name: parse-constant-misses-overflowing-float
description: json.loads(parse_constant=reject) still yields inf for an overflowing literal like 1e999 -- add parse_float that checks math.isfinite too
metadata:
  type: feedback
---

`json.loads(raw, parse_constant=_reject_json_constants)` -- this project's standard guard against
`NaN`/`Infinity` in a request body (raster-chart-viewer `server.py`, MI-10's edit routes) -- does
**not** catch an overflowing number literal: `json.loads("1e999")` is `inf`, and `parse_constant`
is only called for the three bare tokens. Measured 2026-12-15 (MI-10 Stage 5).

**Why:** root `CLAUDE.md` "every float that crosses a boundary is checked for being finite where
it enters"; a body that passes the constant hook can still carry `inf` into stored JSON (where
`allow_nan=False` then raises at write time instead of a clean 400 at parse time).

**How to apply:** pair it with `parse_float=_finite_float` (`float(token)`, `ValueError` unless
`math.isfinite`). Test with `1e999`, not only `NaN`/`Infinity`. RC's routes check `isfinite`
per field after parsing (`mission_layers.py`), which covers the fields they read but not an
opaque stored document. Related: [[project-parse-float-accepts-nan-inf-strings]] (security).
