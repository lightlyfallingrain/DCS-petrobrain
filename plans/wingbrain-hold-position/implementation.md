# Wingbrain hold position implementation

Implementer · defc3fafc693e82238f15a5b57c6363fd437827b · **IMPLEMENTED FOR CIRCLE**

E1 and applicable E4 are covered. Addressed wingmen accept “hold position” and “hold position circle”. The mission hook samples each unit separately, installs a temporary Turning Point with a Circle Orbit, and keeps that center through lease refreshes. Rejoin, replacement and lease expiry use the existing lifecycle. Failure to install the circle leaves existing steering and release ownership in place. Legacy hold goals retain their arrival behavior.

U1 remains open. E2, E3 and E5 depend on stop and stationary heading behavior DCS has not demonstrated. The audio matcher requires an exact match for this order because likely-text fallback otherwise treated “hold position hover” as a circle request. Shipped rules, pronunciations and the command map were regenerated or updated as applicable.

Changed-file format, lint, type, collection and test checks passed for Body (1,703), Aircraft (149) and Audio (886). The Body command-parser malformed input test was also checked after adding a hold-position case (13 passed). Lua 5.1 syntax checks passed for the two changed scripts. The Lua hook harness executes the bridged circle chunk and checks per-aircraft centers, bounded speed, lease refresh, rejoin, expiry and failed application. Rule and command map checks passed.

Ready for independent review. Same-position waypoint activation and the resulting actual orbit have not been flown in DCS. No live check was agreed.
