# Lua scan goals review

Reviewer examined `357b24f649848772f08a26710f831bd83bd6efca` against `ff27230a9`. **NEEDS REVISION**.

## Required finding

- **U1. Automatic 9K113 looks can leave the numeric sector.** The poll supplies the active wedge to `decide`, but the SIGHTING dispatch omits it when calling `_decide_sighting` in `body-layer/src/belief/optic_policy.py`. The latter picks any worthwhile contact within gimbal reach before considering the commanded search raster. In an offline reproduction, shipped “scan bearing 320” registered 305°–335°. At heading 320°, the sight had three reachable sweep steps but chose a known contact at body +40° and aimed at world 000°. Apply the explicit scan bounds to automatic sight looks, including any previously selected automatic look that is now outside the bounds. Preserve the existing deliberate pointing, lock and guidance priorities. Add a regression that exercises the sight decision with contacts both within and outside the world-relative sector.

## Verified

- The shipped speech path and confirmation use the exact numeric bearing. Attention, unaided gaze and the generated optic sweeps use the correct center through turns and north crossing. Existing point scans and the calibrated HUD box remain reachable. U2 removes the five superseded directional bindings and their Python dispatch wrappers.
- Independently passed 293 focused body-layer tests, all 14 shipped Lua files, a byte comparison of shipped speech registrations, the command map, acceptance ledger and diff check. The above reproduction used the shipped rule, task projection and actual optic policy without a live DCS connection.

Next action is implementation of the sight eligibility fix followed by re-review.
