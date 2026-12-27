# WM-B21 exploration

Base revision `be41d2d47042d26a272fac52b982d8b9f45f9def`. The user selected B for Petrobrain, a single-player DCS World simulation add-on. Core use should require neither external downloads nor a full-theatre build. Forest coverage and extra OSM names remain opt-in.

- **Settlement outlines.** The October 5 elevation-cost probe already confirms that a sphere search returns building objects. Measure candidate sweep sizes in sparse and dense areas, including the cost of collecting all positions, then compare outlines with known settlements. Record coverage gaps and per-batch frame cost. [Probe results](../../aircraft-layer/research/2026-10-05-elevation-cost-probe-results.md)
- **Ridges and valleys.** Reuse the existing `terrain_points` mechanism. Compare local classifications with the existing whole-tile output over their shared interior. Record batch time against the 2 ms working budget, time to first classification and disagreement near the edges. Include the documented classifier margin. [Probe store notes](../../world-model/docs/M8_PROBE_STORE.md)
- **Mission enrichment.** The documented workflow accepts a standalone `.miz` before flight. Preserve offline enrichment in the design. [Mission interpreter workflow](../../mission-interpreter/RUN.md)

Next action: establish live probe execution access and verify the two remaining measurements before selecting the runtime design.
