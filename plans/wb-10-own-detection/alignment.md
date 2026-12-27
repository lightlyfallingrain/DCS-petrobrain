# WB-10 alignment

## Goal check

- Role: Goal Aligner. Revision: 172b498fdc21651ec9752c55828bd4b5651e81b9.
- Verdict: ALIGNED for design. Each wingman should build a plausible picture from its own simulated observations at a materially lower CPU cost per observer than Petrovich.

### Player expectations

- **E1** (roadmap): Wingmen can detect different contacts. One wingman's detections do not populate Petrovich's or another wingman's belief. Contacts remain subject to the body-layer perception and uncertainty boundary.
- **E2** (user confirmed): If a wingman's own belief cannot resolve a named target, that wingman reports “no contact,” including when Petrovich knows the target. An unmatched request cannot assign a target. Preserve player-relative command language and the existing separate authority to engage.
- **E3** (roadmap): Comparable spotting conditions should yield broadly similar detection-range and time-to-first-detection distributions, with materially lower CPU cost. Individual observations can differ.

### Findings and scope

- **E2**: WB-7 and `rules/actions.py` currently resolve one player-basis contact for the addressed wingmen. Independence makes mixed outcomes possible on flight-wide commands. Expect each recipient's readback and target state to reflect its own result. Preserve the existing player frame and raise any consequential departure for review.
- **E3**: Paired Petrovich trace and belief-truth files exist in the integration checkout's ignored body-layer logs. Sample representative runs and disclose version, conditions and limits. Compare equivalent spotting opportunities and include misses so selective detections cannot make first-detection distributions look better. Report incremental CPU for comparable workloads, including the usual one-wingman case and supported three-wingman case. Establish provisional quantitative criteria from baseline evidence before tuning and keep private logs untracked.
- WB-11 owns line-of-sight checks. Separate range and timing calibration from terrain occlusion effects. WB-12 owns radio requests for unknown targets and belief transfer. No new live validation requirement is agreed.

Next action: Architect uses these expectations and identifies any baseline limitations or consequential choices before implementation.
