---
name: reuse-existing-card-for-shared-sortie
description: before publishing a new acceptance card, check whether a just-published sibling card already asks the user to fly the exact scenario this fix's live-acceptance needs — update that card in place instead of a near-duplicate
metadata:
  type: feedback
---

On `fix/miz-read-guards` (MI-B2/MI-B5/MI-B6, 2026-12-08), the live-acceptance surface (a normal
mission start, a loaded brief-page image) was byte-for-byte the same sortie `mi-brief-prose`'s
(MI-8) card — published minutes earlier in the same session — already asked for, and that card's
own "Known, filed, non-blocking" section already named this exact gap as open. Publishing a second
card would have split one sortie's worth of checking across two pages the user has to track, and
left the first card's "non-blocking" note stale (describing a gap now fixed) right under a second
card asking them to fly the same mission start again.

**How to apply:** before calling the `test-card` skill, check `docs/acceptance/` for a card from
the same session or the same sortie-scope (same mission, same restart, same route) that already
covers the scenario this fix's acceptance needs. If one exists and is still open/unflown, update it
in place (both the markdown source and the published artifact, via `Artifact` `read` then
`publish` with the same `url`) rather than publishing a new one — correct any now-stale "filed,
non-blocking" language to say the gap is fixed, and consolidate the `#needs-flight` tags for all
items that one sortie clears. This is the same "batch what a single flight can clear" rule applied
to the card itself, not just the ROADMAP tags.

Related: [[project_bl15_stage2_network_exposure_raises_prior_low_findings]] (security's own
precedent for the three items this batch closes).
