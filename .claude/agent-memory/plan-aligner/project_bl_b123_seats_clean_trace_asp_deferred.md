---
name: project_bl_b123_seats_clean_trace_asp_deferred
description: BL-B123 (pilot/copilot seats) traced ALIGNED with no goal check on file; one background-settled expectation (ASP-17V read) had no named home.
metadata:
  type: project
---

BL-B123 (player picks pilot/copilot seat, Petrovich takes the other) had goal-aligner waived by
the user (2026-12-12) — expectations were reconstructed from the ROADMAP entry's verbatim quote
plus the explore-notes' six answered questions. All ten reconstructed expectations traced to a
stage and were met, including the U4 amendment (binoculars kept in the pilot seat).

**Two things worth repeating:**
1. A pre-Architect ROADMAP entry can already explicitly answer a question the plan later poses as
   open (U4 "binoculars in pilot seat?" was already answered "naked eye and binoculars only" in
   the ROADMAP's own settled text from 2026-11-17). The main loop's amendment fixing Stage 3 after
   U4=yes was therefore not just adding a parameter — it corrected a real contradiction the
   original pre-amendment stage would have shipped. Worth checking a plan's open questions against
   its own cited entry files before accepting them as genuinely open.
2. A plan can leave a background "settled" fact (here: "Petrovich-as-pilot may read the ASP-17V,
   never write") completely unaddressed, with no `[[ID]]` or stage naming where it will be picked
   up — not `missing` in the traceability-table sense (nothing contradicts it), just homeless.
   The user had downgraded its importance themselves ("not much use for it"), which is likely why
   it fell through, but the deferral rule (docs/BEHAVIOUR_ALIGNMENT.md) still wants a named target.

**Also useful:** before assuming a plan under-addresses a safety-flavoured expectation (here,
"being fired on is the top priority callout"), `gq.sh` found the mechanism already exists and is
seat-independent (`callouts.py`'s `callout_priority`, `CONTACT_FIRING_SEEN` gets its own
`threat_band`, pinned by `test_callout_priority_firing_seen_outranks_an_ordinary_priority_
attention_event`) — the plan correctly left it untouched rather than reinventing it.
