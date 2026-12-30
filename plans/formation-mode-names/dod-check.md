# Formation mode names verification

DoD · f117e098bcb056345b868401edd463df74945b03 · **PASSED**

The formation guide, comparison procedure, WB-B11 and command reference use the requested names. Traced Mode 1's controller value 2 through the follow goals and the DCS hook's speed, altitude and heading guidance. Traced Mode 2's controller value 1 through native formation and rejoin dispatch. Parsed the example and default TOML and verified the omitted setting still selects paired WB-B9 steering.

The changed text passed whitespace, relative link and heading checks. The command reference parsed as HTML. The documentation-only diff has no runtime, configuration, performance or security effects. Application suites and live DCS checks were outside this verification. WB-B11's comparison stays open. Ready for local integration.
