## Goal check

Goal Aligner · 29c0f8bdd67f445575455fabfd477ddec74295b0 · ALIGNED

WB-B14 lets a simulated wingman notice distant activity and refine uncertain contacts by deliberately looking closer. The player should be able to rely on credible reports even when the wingman's view differs from Petrovich's.

### Accepted expectations

- E1. Each wingman starts with broad unaided coverage, uses binoculars for focused searches and closer examination, then uses the Mi-24 sight where its extra reach helps.
- E2. Each optic trades field of view against detection and identification reach and has its own observation uncertainty. WB-10's independent statistical scan stays lightweight. A detection can fall short of identification.
- E3. WB-11 line of sight applies throughout. A blocked view cannot improve the wingman's visual knowledge.
- E4. Only a stable Mi-24 can gain sight observations. Gentle motion is allowed. Absolute bank must be at most 20°. The current aircraft-relative view must fall within ±60° azimuth and −15° to +20° elevation. Losing either condition stops sight contributions immediately.

### Evidence and implications

WB-10, WB-11 and body-layer/src/wingbrain/wingbrain.py establish independent observations gated by sightlines. Body-layer's optics table in docs/STRUCTURE.md distinguishes field of view from pointing limits (E2, E4).

Inferred from E1–E3 and crew knowledge bounds, binocular search should be capable of finding something previously unseen. Requiring an unaided detection first would cap search reach. Focus should follow plausible search coverage or acquired knowledge. A hidden object's true location must never steer the search. Delayed sightline responses need to respect E4 when contributing observations.

No unresolved user decision. Next, the architect should document the evidence available for gentle motion and current attitude, and how to verify the progression and boundary cases offline.
