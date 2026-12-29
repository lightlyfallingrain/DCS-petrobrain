# WB-B9 · Independent review

Reviewer · f7480f80a70cd6168b1f8a77655df93c3aa12e25 · **NEEDS REVISION**

- **Required** `audio-adapter/tests/test_phonetics.py` reproduces missing pronunciation coverage for “rejoin” in the shipped rule fixture. Add pronunciation coverage through the existing lexicon generation path and verify the resulting fixture and test. The focused run stopped after 13 passed and this failure.
- The production speech path preserves physical reception through the radio client and worker, checks Four’s retained identity and frequency, and distinguishes calls to Three from flight-wide calls and individual Four calls. The body manager resolves shared values from Three and installs both goals before sending either. Verified mission and roster invalidation, Four’s unavailability, both rejoin goals, and release of the partner’s superseded goal through the branch tests.
- The independent body-layer radio, radio-worker, contact-radio and rule-action run passed 178 tests. The DCS trajectory through a paired course change remains unverified. Cover Me and cover roles are deferred.

Next action is implementation of the lexicon fix, then repeat independent review on the resulting revision.
