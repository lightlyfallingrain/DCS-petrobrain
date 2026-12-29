# WB-B14 review

Reviewer · ebd99c41 · APPROVED

The stability finding is resolved by 88ae7ed6. Both sight acquisition and deferred release now use the shared sight-specific attitude-rate check alongside the absolute bank, vertical-speed and body-frame regard limits. The wingman retains the last two distinct attitude timestamps, so a duplicate frame keeps the recorded rate when a late LOS answer arrives. Manager fixtures confirmed that a 45° turn in one simulation second blocks acquisition and deferred release, and that a 5° turn allows both.

Search still chooses focus before inspecting candidates. Closer looks use noisy prior observations. The active optic supplies range tiers, field of view and uncertainty. All draws use the WB-11 gate on the manager path. Deferred sight draws also check current aim and target regard.

Independent checks passed at ebd99c41. All 77 focused tests passed, including generated defaults verification. Ruff lint and format and source mypy passed. Next are performance and security review and full offline verification. No live DCS check was agreed.
