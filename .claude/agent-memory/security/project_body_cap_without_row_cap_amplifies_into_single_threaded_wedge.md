---
name: project_body_cap_without_row_cap_amplifies_into_single_threaded_wedge
description: A shared byte-size body cap reused from a different endpoint's use case can still admit a huge element count, and if each element triggers a synchronous downstream call to a single-threaded server, that is a real wedge vector -- found on mi-brief-nav-edit's nav-recompute, filed MI-B9.
metadata:
  type: project
---

`mission-interpreter/src/service/server.py`'s `_read_body` caps request bodies at
`MAX_MIZ_BODY_BYTES` (100 MB) -- a constant sized for whole `.miz` file uploads, reused by
`POST /missions/{key}/nav-recompute` purely because the byte-cap helper is shared. 100 MB of
minimal JSON objects (`{"mgrs":"..."}`) is still roughly a million-plus array elements, and
`service.nav_edit.recompute_nav_table` makes one **synchronous HTTP call per element** to
world-model's `/mgrs_to_position`. World-model's `HTTPServer` is deliberately single-threaded
(one shared, not-thread-safe `sqlite3.Connection` -- `world-model/src/api/server.py`'s own
module docstring). So one oversized request to mission-interpreter serializes a huge number of
round trips onto world-model's one request-handling thread, wedging every *other* caller's query
for the duration -- a real instance of "unbounded input that wedges a listener," not a
LAN-command-is-fine non-issue, since it's about input *shape*, not content.

**The general lesson: a byte-size cap reused from a different endpoint's sizing rationale does
not bound the *element count* of a JSON array/list body.** Whenever a new route accepts a JSON
array and walks it with a per-element call to something less scalable than the route itself
(a single-threaded downstream server, a per-row DB write, a per-row external process), check for
an explicit row/element-count cap independent of the shared byte cap -- don't assume the byte cap
already covers it just because it exists.

**Why not blocking:** filed as `[[MI-B9]]` rather than a required fix, because this project's
threat model is explicitly LAN-only/single-user with risks "not very high" (root `CLAUDE.md`'s
security scope), the real pilot-brief UI can never send more than a few dozen rows, and the
impact is a temporary stall with no data loss or code execution -- not an automatic block, but
still worth filing given the fix (a row-count constant, same shape as world-model's existing
`_MAX_KIND_FILTERS` guard on `/find_place_by_name`) is cheap.

See [[project_nan_infinity_int_conversion_at_lan_boundary]] for the sibling recurring-category
check (non-finite values at a boundary) that this same pass ran and found already guarded on the
client-receiving side here -- a case where the recurring pattern did *not* repeat.
