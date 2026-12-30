# Independent review

Reviewer · NEEDS REVISION · `f2534aa4c5b88c0be6b1592baa5b7c6a45312d40` at `9fa5f1626f7f05b96109a3cdfdadd848c613b2f1`

## Required finding

- **E2, E5.** The new `flight.fly_to` action in `rules/actions.py` applies the ±2,000,000 m scan coordinate limit to heading-only flight. `mark.here` can retain a valid ownship coordinate outside that range. In an offline Syria fixture using the real mark writer, `mark.here` at x=2,000,100, z=0 wrote mark 1. With ownship then 400 m away, the retained compatibility flight action returned heading 180 while the shipped `fly_to_mark` returned an action-file error. Preserve the supported finite mark position in the location-based path while keeping the steering output bounded. Add a regression through the shipped rule and update the coordinate contract if needed.

## Evidence and next action

- E1, E3 and E4. The shipped offsets use a single lookup, the existing origin-zone UTM math, a full-precision offset write, and one elevation request. Scans share DCS ground-height and radius handling. Corridor endpoint order, route legs, and OBSERV advice remain in the existing paths. Radio and ownship offset behavior are outside the diff's changed behavior.
- The 241 focused tests passed. The Lua checker passed for 14 files, exported command registrations matched the tracked fixture byte for byte, the 89-token command map was current, and `git diff --check` passed. Verification was offline.
- Route the flight-domain finding to implementation and re-review the resulting revision.
