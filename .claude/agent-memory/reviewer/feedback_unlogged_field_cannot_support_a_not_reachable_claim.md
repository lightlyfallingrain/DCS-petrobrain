---
name: feedback_unlogged_field_cannot_support_a_not_reachable_claim
description: A debug report's "every branch requires X, which doesn't hold here, so this isn't a snap artifact" claim can rest on a field (terrain_routine_binding, ias_kmh) that is never written to the trace at all -- parse the raw trace yourself and check which flags it actually carries before trusting the exclusion.
metadata:
  type: feedback
---

BL-16 lift-vector-law, sortie-7/8 fix batch review, 2026-11-30 (`plans/flight-lift-vector/review-
2026-11-30-s7s8.md`, commit `236a31a7`). `debug-2026-11-30-vertical-overshoot.md` claimed the
150 km/h climb overshoot "is not a snap artifact" because every branch that can snap `h_ref` to
measured needs real terrain data, floor proximity, or `ias_kmh < 60` — none applicable mid-cruise
at 150 km/h — so the overshoot had to be the ordinary shaper winding up (which it fixed, correctly
and testably).

Parsing the raw `s8-aircraft_layer_flight_trace.log` directly (not trusting the report's own
summary of it) found two single-frame `h_ref` discontinuities (−19.4 m and +22.0 m) during exactly
the climbs analysed, at 146–154 km/h ground speed, with every *logged* binding flag (`pedal_
binding`, `floor_binding`, `terrain_return`) reading `false`. The report's exclusion of the
remaining candidate, `terrain_routine_binding`, rests on "not applicable... over flat ground" — but
`dbg_terrain_w_floor` (a sibling value, logged) reads a real non-nil `-9.5` at the same frame,
proving real terrain data *is* live mid-cruise. And `terrain_routine_binding` itself is **never
written to `format_trace_line`'s output at all** (confirmed by reading the format string) — the
exact same field a *prior* debug pass on this same file (`[[feedback_debug_reports_own_test_list_
is_a_claim_not_evidence]]`'s own `terrain_routine_binding`!) had already found unobservable and
added a `dbg_` mirror for, which the trace formatter never picked up. So the report asserted an
exclusion that the trace cannot support either way — not "ruled out," but "cannot be read from
this log," stated as if it were the former.

**Why:** a debug report reads as complete when it lists every known branch and a reason each is
excluded. But "the trace doesn't show it" and "it isn't happening" are different claims, and only
checking the report's prose (not the actual field list a trace line carries) conflates them. This
is the same genre of gap as the file-list/prose-vs-diff pattern already in memory, one layer
deeper: here the *report's own evidence citation* (a trace) looked authoritative because it is
real, measured data — but the specific field the exclusion needed was silently absent from it.

**How to apply:** when a debug report excludes a candidate branch/cause by appeal to a log or
trace ("not logged, but the only remaining path" is itself a tell), (1) grep the trace-writing
function's own format string for every field the exclusion depends on, and (2) parse the raw log
yourself for the frames in question rather than reading the report's summarized table. If a field
the claim needs is absent from the format string, the claim is unverifiable from that evidence,
not confirmed by it — say so, and don't let "confirmed not reachable" stand as this batch's
closing word on a user-reported symptom (here: the "oscillating correction" complaint) when a
second, un-ruled-out mechanism could still be contributing. [[feedback_debug_reports_own_test_list_is_a_claim_not_evidence]]
[[feedback_verify_state_not_the_account_of_it]]
