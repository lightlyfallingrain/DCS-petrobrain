# WB-B8 goal alignment

## Goal check

Goal Aligner reviewed revision `6e32ff5ba02faa13f308d422e06a3b69c32a00c7`. Verdict **ALIGNED**.

The wingman's own view should respect cockpit occlusion when acquiring contacts in the simulator.

- **E1** A wingman with a matching aircraft profile uses that profile. A wingman whose type has no profile uses the Mi-24P copilot mask. The user's type rule is explicit and WB-B8 names the Petrobrain copilot mask.
- **E2** A candidate hidden by the applicable profile cannot produce a new visual observation from that scan. A candidate inside the envelope remains eligible for the existing statistical scan and sightline checks. This follows from cockpit occlusion being one gate in independent wingman perception.
- **E3** A wingman's view follows its own aircraft geometry and type independently of the player's aircraft and seat. The current wingman tick already passes its own unit type, and the shared profiles are aircraft-and-station specific.
- **E4** Use the wingman's DCS pitch and bank when a usable sample belongs to that aircraft and scan. The user requested DCS attitude when available. Level pitch and bank are the inferred fallback when a usable pair is unavailable.

Treat the aircraft's copilot profile as the corresponding profile under the roadmap wording. The current registry has a copilot and a pilot profile for Mi-24P, and no other aircraft entries. A separate policy for future pilot-only profiles is outside the present case. Preserve the observed crew's existing selection and fallback behaviour.

## Plan check

Verdict **ALIGNED**.

- E1 and E3 are covered by resolving the existing copilot profile from the wingman's own type each fresh scan, with the shared Mi-24P copilot fallback.
- E2 is covered by applying the mask before the random draw and sightline request. A deferred sightline answer belongs to its original acquisition pose. Later scans test their own pose.
- E3 and E4 are covered by the existing DCS roster telemetry poll and the optional attitude companion. Exact roster identity, census sequence, model-time skew and roster receipt checks keep the attitude tied to the current wingman. Level fallback preserves compatibility with older feeds.

No unresolved user decisions. Implement the plan and verify the normal poll path, including stale or mismatched attitudes, with offline fixtures. Live attitude alignment and sampling cost remain unmeasured.
