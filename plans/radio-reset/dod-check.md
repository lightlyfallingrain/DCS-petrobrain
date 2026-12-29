# Wingman radio reset completion

DoD assessed `666b4368`, with code and tests unchanged from `f42115a2`. **PASSED** for the requested light verification.

- The console keeps the startup radio callbacks during mission reset. The existing radio owners still discard pending traffic and replace the old roster. The regression test checks callback identity and fresh defaults for mission-owned fields.
- Independently ran body-layer Ruff format and lint, mypy, and the reset preservation and radio worker tests. All 13 tests passed. The wider focused run passed 153 tests. Review and risk review approved the same code revision.
- The user requested light checks. The full suite and live sortie are outside this verdict. The supplied logs cannot establish the running process arguments or a mission reset. RA-1 and RA-2 remain closed.

Ready to merge.
