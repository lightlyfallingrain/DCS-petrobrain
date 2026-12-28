# WB-B3 goal alignment

## Goal check

Goal Aligner reviewed revision `fb6874f4b2b3bbefb376b9a346266137e25bdb21`. Verdict **ALIGNED**, with controller scope to verify before design.

The player should be able to change the AI wingmen's formation by radio while flying in single-player DCS World. WB-B3 explicitly calls for investigating the Lua interface and supporting `<callsign> formation <formation type>` for supported types.

- **E1** A valid radio call on the wingman channel requests the named formation through the existing callsign and recipient rules. Unrecognized or inapplicable formation names issue no simulator command. The recognized names should reflect those advertised for the applicable aircraft category.
- **E2** The effect and readback match the actual controller scope. If DCS exposes only a group formation option, offer the change as a flight order. Resolve how individual calls and partial radio reception are handled before claiming that one wingman can change independently or changing the formation of a wider group than addressed.
- **E3** A formation selection changes the formation option. Existing rejoin behavior remains the way to return a wingman from a separate assignment unless DCS evidence establishes a required interaction. Readback can acknowledge an order without implying that DCS completed the manoeuvre.
- **E4** Document the supported Lua API, aircraft categories and named formations. Offline tests should cover recognition, addressing and dispatch. Mark aircraft behavior as unverified in live DCS where evidence consists of documentation and stubs.

E2 and E3 are inferred expectations. Existing wingman rules distinguish individual and multiple radio recipients. Public DCS documentation describes formation as an option for a flight and distinguishes airplane and helicopter values. Verify that distinction, viable controller scope for the player group and the supported names before choosing the command behavior. [DCS formation values](https://wiki.hoggit.us/view/DCS_enum_formation), [DCS setOption](https://wiki.hoggit.us/view/DCS_func_setOption)

Next action is evidence gathering and architecture. Escalate only if the supported simulator scope leaves a consequential player-facing choice.
