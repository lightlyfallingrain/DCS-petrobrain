# WB-B14 — Wingbrain optics use

- [x] **WB-B14 — Wingbrain optics use**

Wingbrain interleaves broad unaided scans with focused binocular searches
and uses noisy estimates from prior observations to direct closer looks.
The statistical model uses each optic’s field of view, detection and
identification ranges, and observation uncertainty. The existing WB-11
line-of-sight checks apply to every optic.

Mi-24P and Mi-24V wingmen can use the narrow sight to refine a binocular
contact. Sight observations require current attitude and velocity, bank
at or below 20° in either direction, and steady movement under the
attitude-rate and vertical-speed gates. The aircraft-relative limits are
±60° azimuth and −15° to +20° elevation. Wingbrain checks these limits
against current attitude when acquiring or releasing a sight observation.
