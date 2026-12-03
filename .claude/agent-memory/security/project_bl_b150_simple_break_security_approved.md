---
name: bl-b150-simple-break-security-approved
description: BL-B150 simple break (flight_control.lua break simplification) — deep analysis APPROVED, no findings; AC-B24 pre-existing and unaffected
metadata:
  type: project
---

BL-B150 simple break (`a3f96922..0d033b3e`, `aircraft-layer`/`body-layer`) removed the break
manoeuvre's own floor/release/collective-hold machinery and flies a break as three ordinary goals
through the unmodified law. Security deep analysis APPROVED, no required fixes
(`plans/flight-lift-vector/security-bl-b150-simple-break.md`).

Pattern worth re-using on future flight-law diffs: when a value newly starts entering the law from
a goal command (here, `law_break_goal`'s `alt_m`/`ias_kmh`), check it is `law_is_finite`-guarded
*before* any write-back to `flight_desired` or any control-facing field — `law_is_finite` itself
(`type(v)=="number" and v==v and v~=math.huge and v~=-math.huge`) correctly rejects NaN/±inf and is
unchanged/reliable across this and prior diffs.

**When a bound/limit entry (wire + Lua + body-layer + `defaults.toml`) is removed alongside the
mechanism it bounded, in all four places at once, that is clean bound removal, not a "last bound
dropped off a live control" defect** — verify with a repo-wide grep for the removed identifier
(none should survive outside dated/superseded comment prose) before flagging it.

**`AC-B24`** (`aircraft-layer/ROADMAP/AC-B24.md`, open, filed 2026-12-03): `law_clamp(v, lo, hi)`'s
two comparisons are both false for NaN, so a non-finite `u_c_rate` would pass through unguarded
into `u_c` — pre-existing, not introduced or worsened by BL-B150 simple break (confirmed: no new
`u_c_rate` source in that diff). Check this again on any future diff that adds a new `u_c_rate`
source — that is the exact gap this item tracks, and it is still open.
