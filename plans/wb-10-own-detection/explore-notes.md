# WB-10 exploration

- Role: orchestrator. Revision: bf28cd62e0ced5690b82c8253bf906322d0d549a.
- Verdict: scope established. Player-facing target selection needs a decision before design.
- Each wingbrain scans from its own aircraft and maintains its own belief. Compare detection range and time to detect against Petrovich’s sortie traces and measure CPU cost. Acceptance thresholds remain open.
- WB-7 currently resolves named targets with the player’s frame and shared belief. WB-12 owns radio requests for unknown targets and belief transfer. WB-11 owns line-of-sight checks.
- Open decision: when only Petrovich knows the requested target, should the wingman report no contact or may the existing target command still resolve the contact from Petrovich’s belief until WB-12?
- Next: confirm target selection behavior with the user, then send the agreed scope to Goal Aligner.
