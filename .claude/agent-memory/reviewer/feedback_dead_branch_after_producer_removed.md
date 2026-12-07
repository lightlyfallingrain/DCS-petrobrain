---
name: dead-branch-after-producer-removed
description: When a diff removes the only producer of a discriminant value (e.g. a kind/tag), check every consumer branch keyed on that value for now-unreachable code -- don't just confirm callers handle the empty/default case gracefully.
metadata:
  type: feedback
---

Caught during re-review of `fix/briefing-give-up-timer` (`1f025200`, 2026-12-07): the Implementer
removed the only call site that could ever set `group.world_ref.name_matches` non-empty (dropped
`find_place_by_name` on group names -- user decision, groups are mission data, never world-model
queryable). The consumer branch keyed on that value, `schema/build.py::_build_important_locations`'s
`kind="unit_group"` loop, was left in place -- now permanently dead -- along with the `kind: str  #
"unit_group" | "trigger_zone"` type comment and a test that was loosened from an exact assertion to
`in ("unit_group", "trigger_zone")` rather than tightened to prove the branch gone. The test change
was the tell: a test loosened to tolerate a value, right next to a diff that removed the only
producer of that value, is a different shape from a test tightened because a branch was removed.

**Why I almost missed it:** my first pass asked "does every consumer behave sensibly when
`name_matches` is `()`?" and all of them did (fallback to nearest settlement, `None` place name, no
crash) -- so I was ready to approve. The user had to state directly that a group was never *world*
data to begin with, which reframed the dead branch as a required fix (wrong mechanism, not just
stale code) rather than an optional cleanup.

**How to apply:** whenever a diff removes the sole producer of a tagged/keyed value (an enum member,
a dict key, a `kind` string), grep every consumer of that key, not just the ones the diff touched,
and ask two separate questions: (1) does it degrade gracefully on the now-permanent default, and
(2) can the branch that used to key off the removed value still fire at all -- if not, it is dead
code to flag, and if its *existence* also violated a project rule (data ownership, a "never queryable"
boundary), it is a required fix, not optional. A test loosened into an `in (...)` tolerance instead of
tightened to an exact value, next to a producer removal, is the signal to go looking.

See also [[feedback_do_not_reinvent_the_wheel]] -- a different flavor of the same root cause (code
kept around past the point its justification held).
