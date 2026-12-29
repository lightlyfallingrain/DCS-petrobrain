# WB-B14 performance and security

Performance & Security · 76f6aed2 · APPROVED

- **Performance approved.** Each scan still traverses candidates in linear time and selects one optic per pass. The LOS path keeps the existing shared 12-ray budget and request/cache freshness checks. Added per-wingman state holds two attitude samples and one estimated follow-up point. Optic thresholds cache at most three variants per object type. A local benchmark with 1,000 synthetic candidates and a blocked LOS stub measured median scan time of 0.306 ms on 9f2feb8a and 0.559 ms on this revision, across four runs of 180 scans each. This measures scan CPU cost apart from live DCS and LOS transport.
- **Security approved.** The current manager filters nonfinite candidate positions and joins attitude to the mission and current snapshot. The sight rejects unavailable or inconsistent motion inputs and rechecks eligibility and regard before releasing a pending observation. Follow-up uses a perturbed estimate. The observation payload continues to keep simulator object IDs and positions outside belief. No new transport route, dependency, dynamic execution, or sensitive tracked material.

Verification included 51 passing focused optics and sightline tests and a clean diff check. No required fixes. Next action is independent DoD verification.
