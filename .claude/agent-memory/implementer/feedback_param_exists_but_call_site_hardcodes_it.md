---
name: feedback_param_exists_but_call_site_hardcodes_it
description: when threading an existing param into a new branch, grep every call site for that param passed as a bare literal (on_ground=False) before trusting the plumbing is live
metadata:
  type: feedback
---

BL-15 Stage 2 option-A fix (2026-12-05): `belief.briefing.advance_briefing_state` already had an
`on_ground: bool` parameter, already correctly consumed by `_advance_on_reset`. The task was to
make `_apply_route_result`'s error branch and `_apply_give_up_timer`'s `"lookup"` branch respect
it too. Threading the parameter through those two functions would have been silently inert: the
one call site that reaches both (`body.py`'s `_advance_mission_briefing`, the per-poll non-reset
call) was passing `on_ground=False` as a hardcoded literal, unconditionally — not a variable read
from `crew_console.on_ground` the way the sibling reset call site (`_maybe_start_mission_
briefing`) already did.

**Why:** a parameter existing on a function's signature, with correct type hints and a plausible
default, reads as "already wired" — mypy will not catch a literal `False` passed where a variable
belongs, and a quick skim of the function body gives no signal that the caller is the broken link.
The bug was at the call site, not in the function being extended.

**How to apply:** before trusting that an existing parameter is live, `grep` every call site of
the function for that parameter name as a bare `=True`/`=False`/literal, not just a variable name.
If a call site hardcodes it while a sibling call site reads it from real state, that is the actual
defect, independent of whatever new branch logic the task asked for — fix the wiring first, or the
new logic will be correct and dead at the same time. Worth repeating whenever a task says "make
branch X respect parameter Y" and Y already exists on the signature.
