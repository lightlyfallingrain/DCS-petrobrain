# WB-B5 review

Reviewer verdict **NEEDS REVISION** at `0fe91a4517904e2d7b1935e15e55ced1cef851eb`.

- Required fix. `body-layer/src/wingbrain/manager.py:293` drains commands before the next flight sample, and `body-layer/src/wingbrain/wingbrain.py:286` has no age check. A missing world snapshot keeps the prior state. The manager's simulation-time skew check is for perception candidates and does not apply here. I primed a wingman at simulation time 100, suppressed world snapshots, then polled at simulation time 130 with a break queued. The manager sent a new `fly_to` using the 30-second-old position, heading and speed. Require a recent sample for WB-B5 using the existing simulation-time skew allowance where the current clock is known, preserve the current goal on refusal, and add a regression with a stale sample and a progressing player clock.

U1 recipient filtering, the 90° grid-corrected waypoint, supersession, and rejoin work with a recent sample. U2 uses measured speed with a 200 km/h floor and existing wire limits. Body-layer focused tests passed (179), audio matcher tests passed (98), generated defaults and shipped rules fixture match, and the command map is current. Live DCS turn and acceleration remain unverified. Next, implement and independently review the stale-sample fix.
