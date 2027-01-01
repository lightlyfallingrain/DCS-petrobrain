# AC-9 Gazelle implementation

**Implementer · READY FOR REVIEW · 1bdee234769507695403a4d72c5b36b38e433874**

- **U1 delivered.** DCS native seat heartbeats select the Pilot or Copilot profile for SA342M, SA342L and SA342Minigun. The saved Intercom1 and Main assignments drive the existing capture and crew hold paths. A fresh seat gets crew and simulated flight playback before a press. The radio worker joins the flight at the shared software frequency. The Mi-8 and Mi-24P paths retain their existing handling.
- **U2 delivered.** The Windows collector reads saved plain buttons 1–32 as data. It selects the DCS profile under Windows Saved Games or the local override. Unique device matching and neutral rearming guard focus, seat, and device transitions. Interrupted recordings are discarded, including a direct change to the other channel between capture polls.
- At `dff6e7d7c`, the subproject verification command passed format, lint, types, collection and targeted tests for aircraft (79), audio (54) and body (54). Lua 5.1 syntax and staged whitespace passed. Tests exercised both seat profiles, WinMM and foreground stand-ins, collector and playback gates, capture disposition, and a flight call with a reply.
- The capture CLI help now covers collector intercom, simulated flight radio and the Gazelle’s saved seat assignments. Verified the rendered help at the normal entry point. Ruff lint and format and all 13 DCS PTT tests passed.
- Gazelle capture rechecks continuity after recording stops. The collector rotates the capture ID at each new press and on device, focus or seat loss. Tests cover loss after the release edge and a second call during the tail, a normal radio release, and the legacy polling cadence. Saved-profile enumeration stops on the first entry over the cap. Aircraft and audio format, lint, types, collection and 56/59 targeted tests passed at `1bdee2347`.
- The orchestrator parsed the owner's supplied saved profile and confirmed the Intercom1 and Main signatures. Synthetic fixtures use those signatures. No live Windows or DCS session was available. Hardware and VR focus, seat changes, pause, and audible conversation remain unverified. Default-only assignments and ambiguous same-model joystick instances fall outside saved plain-button support.

Next action is independent review and verification.
