# WB-B8 goal alignment

## Goal check

Goal Aligner reviewed revision `5d19b7edb`. Verdict **ALIGNED**.

The wingman's own view should respect cockpit occlusion when acquiring contacts in the simulator.

- **E1** A wingman with a matching aircraft profile uses that profile. A wingman whose type has no profile uses the Mi-24P copilot mask. The user's type rule is explicit and WB-B8 names the Petrobrain copilot mask.
- **E2** A candidate hidden by the applicable profile cannot produce a new visual observation from that scan. A candidate inside the envelope remains eligible for the existing statistical scan and sightline checks. This follows from cockpit occlusion being one gate in independent wingman perception.
- **E3** A wingman's view follows its own aircraft geometry and type independently of the player's aircraft and seat. The current wingman tick already passes its own unit type, and the shared profiles are aircraft-and-station specific.

Treat the aircraft's copilot profile as the corresponding profile under the roadmap wording. The current registry has a copilot and a pilot profile for Mi-24P, and no other aircraft entries. A separate policy for future pilot-only profiles is outside the present case. Preserve the observed crew's existing selection and fallback behaviour.

Next action is architecture. Check which attitude inputs are available through the normal wingman update and define offline cases for profile precedence and fallback.
