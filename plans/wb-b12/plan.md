# WB-B12 visual contact and rejoin

Architect reviewed `1518abe85b68526eb93d2a4a828b0a16e0333960`. **DESIGNED FOR REVIEW.** [Aligned outcomes E1–E7](alignment.md).

Gate Wingbrain-guided formation and rejoin on the follower’s own visual identification. Lua chooses how to recover. Preserve the WB-B11 native comparison.

## 1. Visual contact and Lua trigger

- Resolve formation assignments and temporary leads to unique current mission identities. During Four’s fallback also track Three. Use the same `WingmanPerception` scan rules for eyes and binoculars, including range, field of view, cockpit masking, statistical detection and valid line of sight (LOS). Reuse the bounded sightline budget. Admit the player only for lead observation from another aircraft.
- Associate fresh sightings using expected position, formation context and track continuity within observation uncertainty. Keep multiple plausible aircraft ambiguous. Once a uniquely supported track is available, check consistency against the assigned aircraft using the perception source’s private observation-to-DCS-object binding. Require a new sighting after identity loss or ID reuse. Lua and belief receive status and uncertain position. Only the admitted effector uses live geometry for guidance.
- Emit `wingman-no-visual` through the existing wingman-role dispatcher on initial or lost visual, with rearm on reacquisition or a new lead or recovery episode. In `wingman.lua`, read checked status and position cues to choose search or radio. Guard delayed triggers by episode, lead, goal, member, mission and current visual status. Search near a sighting, heard position or briefing cue. With no estimate, scan briefly on the current course. Bound deadlines and evidence freshness in simulation time.

## 2. Formation admission and DCS handover

- Gate initial follow, individual or paired rejoin, task completion and periodic refresh through one admission boundary. While visual is absent, use bounded independent guidance even if Lua is absent or fails. Preserve explicit holds, separate assignments and intentional detach.
- Keep slot assignment and use the sequenced lease to replace active follow without a native reset during live recovery. Install a continuing course or terminal positive-speed orbit before transit ends. Generic `fly_to` can hand back to native formation, and generic helicopter hold can hover. On Wingbrain shutdown or command bridge expiry, release owned guidance to DCS using the existing cleanup and retry path. The visual gate applies while Wingbrain owns guidance.

## 3. Radio, signal flare and rendezvous

- After unsuccessful search, request position through typed addressed radio. Three answers Four. Petrovich answers for One. Use own-aircraft navigation state, acknowledge the heard report and steer toward the reported point while scanning. Scope requests and replies to sender, recipient, frequency, mission and episode. Reception is independent of player audio. After a bounded search and unanswered request to Three, Four temporarily follows One using the same visual gate. For other assigned leads, use radio only if an established respondent and route exist.
- Lua may request one signal flare per recovery episode when a modeled-capable Mi-24 or Mi-8 lead is hard to find or distinguish. On addressed receipt, the lead’s Lua rule calls a checked effector for that lead, including Petrovich for One or the wingman rule for Three. Deduplicate acceptance by mission, lead and request. The effector creates one short-lived Petrobrain effect from the lead’s fresh position with a selected color and simulation timestamp. The lead radios that color after effect acceptance. A retry can report the same color without creating another flare. This slice simulates the effect in Petrobrain independently of DCS aircraft actuation, export or rendering.
- Keep effect origin and source private to the body-layer perception path. Detect it separately for each observer using range, field of view, cockpit masking and the bounded point LOS ray path. Use a bounded simulated visibility input for the flare, informed by reliable mission visibility where available. Unavailable weather uses a conservative modeled limit. Ordinary scans retain their current visibility model. Return only uncertain visual cues. Match a fresh sighting to the heard report by color, time and uncertain direction. A match guides search or resolves a unique already-detected aircraft track, followed by the private aircraft identity check. A visible flare alone leaves aircraft visual unconfirmed. Keep the existing position request and fallback available throughout. Expire the effect and episode evidence by simulation time and clear them on mission change.
- Start rendezvous transit only on an addressed player command received over radio. Resolve its waypoint or mark and bind the point to recipient and mission. A stored point and task completion leave normal recovery in effect. The returning element’s lead navigates and orbits while its follower keeps its own visual gate. A heard “rejoin here” replaces the point with the lead’s position at transmission. Lead arrival at the point or a recall still requires visual before rejoin.

## 4. Four’s return to Three

- Lua reads Four’s checked formation status. Enter established after stable proximity to the assigned slot with matched motion for a bounded dwell. Goal acceptance leaves Four closing. Preserve established across brief slot excursions while valid guidance and visual continue.
- While closing on temporary lead One or Two, Four’s fresh identified sighting of Three triggers an immediate Lua handoff. If already established, Four holds its slot while Three closes. Use Four’s fresh uncertain track to recognize Three settled relative to the known formation, with bounded position and relative motion over a short dwell. The visual check works on split frequencies and keeps peer goals private.
- Reevaluate on perception or formation-status changes. After confirmed settlement, switch only with fresh visual. An accepted handoff ends temporary assignment and invalidates its timers. A stale or rejected handoff preserves valid current guidance. Use bounded tuning for formation thresholds.

## Verification

1. Replay first acquisition, loss, occlusion, unavailable LOS, the player as lead, same-type ambiguity and reused identity. Verify shared scanning and eligible optics. Run shipped Lua rules and check correct actor, once-per-episode delivery, timer invalidation and a working gate if Lua fails.
2. Exercise loopback radio with split frequencies, late replies, retuning, missed orders and muted player audio. Use offline synthetic fixtures for One and Three that run request, single effect acceptance, actual color reply and observer detection without DCS flare data. Cover duplicate and failed acceptance, mission change, stale or wrong-color cues, masks, poor weather, blocked LOS, and a visible flare with a hidden lead. Verify unique track resolution, persistent ambiguity and standard fallback.
3. Exercise task completion with a stored point, heard rendezvous and recall, positive-speed orbit in both aircraft categories, and Four’s closing, established and stale-handoff cases. Test the bridge and Lua 5.1 hook for replacement, pause, retries and DCS handover on shutdown or command expiry. Run relevant full suites, generated defaults and shipped-rule checks. Record DCS observations separately.

## Decisions Requiring User Input

**Answered**

- **U1 Answered.** Start with Wingbrain-controlled formation, including explicit Wingbrain assignments.
- **U2 Answered.** Four switches to One after a bounded search and unanswered position request to Three.
- **U3 Answered.** Lua handles `wingman-no-visual`.
- **U4 Answered.** Lead sightings use ordinary scanning rules with eyes or binoculars.
- **U5 Answered.** A received player command starts rendezvous. Four returns to Three on visual while closing on One or Two. Once established, Four waits until Three joins and Four has visual.
- **U6 Answered.** Hand control back to DCS on Wingbrain shutdown or command bridge expiry.
- **U7 Answered.** Simulate signal flares in Petrobrain for capable Mi-24 and Mi-8 leads receiving a request. The lead radios the simulated flare’s actual color. A matching observed flare aids search or identification.

Next action is goal alignment before implementation.
