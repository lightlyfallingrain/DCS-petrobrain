# WB-B4 definition of done

DoD verdict **FAILED** at `68869fd8`. Review and Performance & Security approved the implementation. The full audio-adapter suite found a generated pronunciation lexicon regression.

- `tests/test_phonetics.py::TestLexicon::test_every_expected_word_is_in_the_lexicon` reports missing rule words `cover` and `me`. Full audio result was 1 failed, 1137 passed and 2 skipped. The baseline had 1137 passed and 2 skipped.
- Audio-adapter verification passed with 96 targeted tests. Lua 5.1 syntax, command map, diff whitespace, all 13 rule files, regenerated shipped recognition fixture and tuning defaults passed. Aircraft-layer and body-layer suites had started but had not completed at the time of the failure.
- U1 was verified manually against the user direction and plan. The decision ledger currently misses the Answered marker. The callsign is recognized on wingman radio, eligible recipients result in one flight-wide request through HTTP and loopback UDP to fixed stock action 119, and replies describe submission or transport failure. WB-B4 and the command map record the workaround. Addressed dispatch remains open in WB-B4.
- Live Mi-24P shortcut execution and interaction with active Wingbrain tasks remain unverified.

Next action is to regenerate the audio pronunciation lexicon for the added rule words, review the repair and repeat verification before merge.
