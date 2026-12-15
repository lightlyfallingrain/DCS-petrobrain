---
name: replay-the-rule-over-flown-traces-before-adding-mechanism
description: BL-B154 amendment 8 — an open-loop replay of a candidate rule over the flown traces killed a planned extra mechanism (trim fade) and surfaced the real second cause (the take); do it before designing safeguards
type: feedback
---

When a plan changes how a learnt or estimated value is formed (BL-B154's sideslip at rest: one learnt number
became a function of speed plus a learnt trim), replay the candidate rule open loop over the recorder traces
already on disk before adding any safeguard around it.

**Why:** In amendment 8 (2026-12-06) the brief asked that the trim "not carry a 150 km/h error into 250 km/h",
and the natural design was a trim that fades with speed. The replay over cards 2 to 6 showed the fade gains
nothing (card 5: 59 s outside 1 deg carried, 62 to 75 s with a fade), so it was not built. The same replay
showed where the large values actually come from: every trim over 1.5 deg was a take made with the ball out
(up to 12 deg), which nobody had named as a cause. That became D8-3 and U87. Neither finding was reachable by
reasoning about the mechanism.

**How to apply:**
- The quantity must be replayable open loop: here the nose's offset is (value held) minus (sideslip flown), and
  the sideslip is the aircraft's, not the law's. Say in the plan why the replay is valid, and what it cannot
  show (anything closed loop, such as the take, goes to the toy bench).
- Print, per card, where the candidate's state is largest, not only the averages. The outliers name the next
  cause.
- A worktree-isolated architect may not copy a candidate over law files even temporarily (the classifier
  refuses it, correctly: "design only"). Bench a candidate through the `ONE_LAW_LUA` / `TOY_LUA` environment
  variables on scratch copies, and say plainly in the plan that the existing pytest bench was not run on it.
- Related: [[find-n-in-the-repo]] (role file, "Find N in the repo before accepting N is more than we need").
