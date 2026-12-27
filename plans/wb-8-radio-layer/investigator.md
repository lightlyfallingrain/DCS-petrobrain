# WB-8 Mi-24 cockpit radio investigation

Role: Investigator
Assessed revision: `34e2a8988ea14195188642ae87f3fd6838935333`
Verdict: **Separate source controls corroborated. Native routing and live frequency unverified.**

- The installed DCS 2.9.29.27278 cockpit dump lists separate SPU-8 mode inputs for pilot
  (455) and operator (659), plus a distinct operator ICS/Radio input (660).
  [Command surface](../../aircraft-layer/research/mi24p-command-surface.md#L2392)
- The Eagle Dynamics quickstart shows R-863 and R-828 panels in the pilot cockpit and a
  separate operator SPU-8 station. This supports pilot-controlled tuning and an operator
  audio control. The diagrams leave native operator routing open.
  [Pilot panels](https://www.digitalcombatsimulator.com/upload/iblock/59d/1rf65al0rtr0f5fw0atpybulknj6c72n/DCS%20Mi-24P%20QuickStart%20RU.pdf#page=11)
  · [Operator panel](https://www.digitalcombatsimulator.com/upload/iblock/59d/1rf65al0rtr0f5fw0atpybulknj6c72n/DCS%20Mi-24P%20QuickStart%20RU.pdf#page=22)
- SRS uses 455 and 659 independently for source selection in the respective seats and reads
  the same tuned devices 49 and 51 for both. It uses 660 for intercom hot mic and operator
  PTT 856 for the intercom detent. This is evidence for reading the devices and a strong
  precedent for seat-local source selection. Live DCS behaviour, including whether 660
  affects native transmit or receive gating, remains unobserved here.
  [SRS Mi-24P implementation](https://github.com/ciribob/DCS-SimpleRadioStandalone/blob/master/Scripts/DCS-SRS/Scripts/DCS-SRS-Modules/Mi24P.lua)

The approved 455-only assumption conflicts with the SRS source mapping. Escalate that specific
choice before changing it. The shared tuning and resolved Hz contract can proceed independently.
Available artifacts contain no live observation of preset changes on devices 49/51 or an
operator test with 455 and 659 set to different radios.
