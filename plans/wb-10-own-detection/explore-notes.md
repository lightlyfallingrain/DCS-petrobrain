# WB-10 exploration

- Role: orchestrator. Revision: bf28cd62e0ced5690b82c8253bf906322d0d549a.
- Verdict: scope established and target selection behavior confirmed.
- Each wingbrain scans from its own aircraft and maintains its own belief. Compare detection range and time to detect against Petrovich’s sortie traces and measure CPU cost. Acceptance thresholds remain open.
- WB-7 currently resolves named targets with the player’s frame and shared belief. WB-12 owns radio requests for unknown targets and belief transfer. WB-11 owns line-of-sight checks.
- Accepted: the wingman reports “no contact” when its own belief cannot resolve a named target, even if Petrovich knows it.
- Next: Goal Aligner checks scope and the proposed measurement approach.
