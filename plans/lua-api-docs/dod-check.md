# Lua API documentation DoD

- Role — independent DoD, Codex light workflow
- Reviewed revision — `c31d6371d432ca09f32e6d144138645e463c5cc0`
- Verdict — PASSED

The documentation adds a signature-first reference with purpose, arguments and returns, links it from the authoring guide and explains the existing rule state lifetime. Scope is limited to Markdown. No executable, configuration, performance or security changes or milestone updates apply.

The earlier return-contract findings are resolved. I traced the revised hover reasons, scan fields, mode-1 speed fields and fractional digit formatting to their implementations. I also checked the zero heading returned by mark and waypoint steering when already within range.

`git diff --check main..HEAD -- body-layer/config/rules` passed. A standalone check verified relative links, local anchors and return annotations in all 114 reference entries. The subproject check wrapper requires a usable local virtual environment, which this checkout lacks. Verification was static for this Markdown change.

Ready for local integration.
