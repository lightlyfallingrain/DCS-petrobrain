# WB-B3 goal alignment

## Goal check

Goal Aligner reviewed the request at revision `fb6874f4b2b3bbefb376b9a346266137e25bdb21`. Verdict **ALIGNED**.

The player should be able to change the AI wingmen's formation by radio while flying in single-player DCS World. WB-B3 explicitly calls for investigating the Lua interface and supporting `<callsign> formation <formation type>` for supported types.

- **E1** A valid radio call on the wingman channel requests the named formation through the existing callsign and recipient rules. Unrecognized or inapplicable formation names cause no DCS formation option change. Advertised names describe their applicable aircraft category.
- **E2** The effect and readback match the actual controller scope. If DCS exposes only a group formation option, offer the change as a flight order. Resolve how individual calls and partial radio reception are handled before claiming that one wingman can change independently or changing the formation of a wider group than addressed.
- **E3** A formation selection changes the formation option. Existing rejoin behavior remains the way to return a wingman from a separate assignment unless DCS evidence establishes a required interaction. Readback can acknowledge an order without implying that DCS completed the manoeuvre.
- **E4** Document the supported Lua API, aircraft categories and named formations. Offline tests should cover recognition, addressing and dispatch. Mark aircraft behavior as unverified in live DCS where evidence consists of documentation and stubs.

E2 and E3 are inferred expectations. Existing wingman rules distinguish individual and multiple radio recipients. Public DCS documentation describes formation as an option for a flight and distinguishes airplane and helicopter values. Verify that distinction, viable controller scope for the player group and the supported names before choosing the command behavior. [DCS formation values](https://wiki.hoggit.us/view/DCS_enum_formation), [DCS setOption](https://wiki.hoggit.us/view/DCS_func_setOption)

## Plan check

Goal Aligner reviewed revision `8fb13985c8c8cf0d89cd1f9a5266fc03c1654401`. Verdict **ALIGNED**.

- **E1 / E4** The finite ordinary shapes, category checks and default spacing follow the documented group option. The evidence supports a category table and offline dispatch verification. Live behavior in the player-led flight remains unverified. Specialized presets lack a general category applicability contract and spacing selection is outside the requested phrase.
- **E2** Explicit flight and implicit whole-flight addressing agree with existing addressing. Comparing the complete active roster with the recipients and separately rejecting numbered calls prevents broadening a call, even when only one wingman remains. Empty reception is silent.
- **E3** Formation uses its own group option and leaves current assignments to the ordinary goal and rejoin paths. A readback confirms sending the request only. Keep that distinction visible in the wording since the Lua category guard can decline an otherwise recognized name and transport acceptance cannot report DCS application.

No unresolved user decision. Next action is implementation and offline verification.
