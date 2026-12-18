# BL-B172 scan/target/engage boresight — flight card (2026-12-18)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation
video game; targets are simulated mission units, nothing here touches real hardware.

Branch: **`feature/bl-b172-boresight`** (checkout in the repo root, or fly from the worktree).
Plan: `plans/bl-b172-boresight/plan.md` — the five settled decisions are in its D1–D5.

## Setup (Mac)
- Restart **audio-adapter** and **body-layer** as usual (launcher, or `./run-audio-adapter.sh`,
  `./run-body-layer.sh` from `run-scripts/`).
- Windows: nothing extra to deploy.
- A mission with ground groups ahead; copilot seat with Petrovich for the sight checks,
  pilot seat is fine for scan/target.

## Blocks
1. **★ Prize — scan first, then target.** Point the nose at empty ground ahead (nothing
   reported there). *"Target boresight."* Expect a scan of the nose area; when a group
   comes into the nose, expect the target readback on its own. Record: how long until it
   found something; did the readback name the right unit?
2. **Blank means blank.** Point at clearly empty sky/ground. *"Target boresight."* Expect,
   after the scan window (~15 s): *"Unable, nothing on the nose."* Record: timing about right?
3. **Known target.** With a group already reported ahead, put it in the HUD centre.
   *"Target boresight."* Expect an immediate target (its most dangerous unit, or the
   "Which one?" question if a nearer group competes). Record: right unit?
4. **Engage needs it known.** Point at empty ground. *"Engage boresight."* Expect an
   immediate *"Unable, nothing on the nose."* — **no scan first** (that asymmetry with
   block 1 is deliberate). Then put a known group on the nose and *"engage boresight"* →
   the run starts on the dangerous unit.
5. **Exact engage.** Mumble the verb: *"engaje boresight"* (or say it badly on purpose).
   Expect "say again", **never** an engagement. Same for a garbled "boresight".
6. **Scan.** *"Scan boresight."* Binoculars/sight (if OBSERV already on) should work the
   nose box only. *"Cancel scan"* ends it. Record: does the glass stay on the nose while
   you manoeuvre gently?
7. **Pitched nose.** In a shallow dive toward a group, *"target boresight."* The group low
   ahead in the HUD should still count (elevation is nose-relative, down to −14.9°).
8. **15-second window feel.** Block 1 again after the flight: was F2's 15 s too short/long
   while holding the nose on? (Tunable: `belief.boresight.BORESIGHT_TARGET_SCAN_TIMEOUT_S`.)

## Bring back
- Blocks 1–3: what he targeted, and was it what you had on the nose?
- Block 5: did anything engage that should not have? (Worst failure mode — say so plainly.)
- Block 8: the window length you'd want.
- Anything that surprised you — worth more than anything on this list.
