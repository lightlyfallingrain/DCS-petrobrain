# WB-B14 wingman optics

Architect · 970ed47a · READY

Give each DCS World wingman its own visual scan progression. Keep WB-10's statistical model and WB-11's sightlines as the observation path. The output remains a noisy visual observation fed into the wingman's existing belief. Scope covers simulated perception only.

## Design

- Keep cadence, exposure cap, candidate rotation and ray budget. Choose one active look before walking candidates. Start unaided and spend most scans in broad coverage. Interleave binocular search and closer-look slots. Use a small deterministic heading-relative sweep with shallow depression and a level row, with angular spacing based on the binocular field of view. Advance it independently of candidate data. Reserve recurring search slots even when there are known contacts.
- For closer looks, retain one recent unresolved sighting per wingman as a private noisy estimated point, using the observation's perturbed bearing and range and an independently perturbed elevation. Expire it on a bounded simulation-time horizon. Use it for binocular follow-up and, if a binocular sighting still lacked identification, a subsequent narrow sight look. Use narrow sight for extra reach and narrower field. Centre the look from the estimated point and current ownship pose. A missing, expired or ineligible follow-up returns to scanning. The aim never follows an object ID into the truth snapshot.
- Reuse Optic, tier_ranges, look_sigma_m, within_optic_fov and body_relative_direction. Cache thresholds by object type and optic. Preserve WB-10's broad horizontal off-axis loss for unaided looks. Use the instrument cone for focused looks and use each optic's own threshold and range cap. Use the current co-pilot cockpit mask for unaided and binocular views. Record the optic in the draw and its position uncertainty while preserving the visual source and opaque contact continuity. Draw only once for a candidate and retain the same WB-11 gate.
- Reuse the manager's mission-matched, skew-checked wingman attitude sidecar and the wingman's joined DCS velocity. Pass sight eligibility explicitly from Wingbrain.tick, with missing or nonfinite inputs disabling the sight. Accept Mi-24 family names with explicit supported DCS variants. Bank at both signed 20° boundaries is allowed. Use absolute vertical velocity as the other stability proxy with a bounded tuning default (gentle climb or descent permitted). Forward movement is permitted. Treat the proxy as game behaviour. Apply existing field-of-regard limits to both aim and candidate direction in the current pitched and banked aircraft frame.
- Store enough aim information to revalidate deferred sight draws. Before retaining or releasing one, check current eligibility and current body-frame regard for both the original aim and current target. Drop invalid draws even on ticks before the next scan. Keep the original exposure's optic, position and timestamp for estimates. The existing sightline cache and request lifetime determine whether the answer is valid.
- Reuse existing feeds and keep the scan single-pass. Bound new calibration and generate tuning defaults per body-layer instructions.

## Verification

Fixture-test unaided continuity, discovery outside unaided reach, binocular follow-up from estimates, narrow sight range and uncertainty, blind search with candidates reordered, bank and gimbal boundaries with nonzero attitude, missing or excessive movement, another aircraft, and a pending clear after losing eligibility. Exercise the manager path with sidecar and LOS fixtures, including blocked and stale data. Run body-layer checks, generated defaults verification and full tests.

## Decisions Requiring User Input

**Answered** — none. Sweeps, follow-up lifetime and stability proxy are reversible simulation calibration. Next action is implementation and offline verification.
