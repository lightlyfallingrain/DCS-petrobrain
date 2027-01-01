# AC-9 Gazelle implementation

**Implementer · READY FOR REVIEW · dff6e7d7c417e463704640d37977969c5bddad1a**

- **U1 delivered.** DCS native seat heartbeats select the Pilot or Copilot profile for SA342M, SA342L and SA342Minigun. The saved Intercom1 and Main assignments drive the existing capture and crew hold paths. A fresh seat gets crew and simulated flight playback before a press. The radio worker joins the flight at the shared software frequency. The Mi-8 and Mi-24P paths retain their existing handling.
- **U2 delivered.** The Windows collector reads saved plain buttons 1–32 as data. It selects the DCS profile under Windows Saved Games or the local override. Unique device matching and neutral rearming guard focus, seat, and device transitions. Interrupted recordings are discarded, including a direct change to the other channel between capture polls.
- The subproject verification command passed format, lint, types, collection and targeted tests for aircraft (79), audio (54) and body (54). Lua 5.1 syntax and staged whitespace passed. Tests exercised both seat profiles, WinMM and foreground stand-ins, collector and playback gates, capture disposition, and a flight call with a reply.
- No live Windows or DCS session was available. Actual saved signatures, hardware and VR focus, seat changes, pause, and audible conversation remain unverified. Default-only assignments and ambiguous same-model joystick instances fall outside saved plain-button support.

Next action is independent review and verification.
