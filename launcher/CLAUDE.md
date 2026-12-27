# Launcher

Curses UI to start, stop and observe services on one machine. Independent helper; no crew behaviour depends on it. Track work under todo/backlog/X-B40.md.

## Constraints
- Stdlib-only runtime. Drive existing run-scripts/run-*.sh, never duplicate their launch commands.
- Scripts must forward "$@". Discover flags from --help; read values and autostart from existing petrobrain.env conventions.
- Keep child stdin open but unwritten; EOF can terminate services.
- Preserve process-group cleanup and platform-specific handling. Keep this helper simple: no UI option-value editing or persistent toggle state unless explicitly requested.
- No machine-specific values in tracked files.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh launcher --verify`
- `.claude/scripts/fast-tests.sh --full launcher`

Test pure parsing and service configuration automatically; verify terminal UI and process lifecycle on Mac/WSL as applicable.

## References
`src/launcher/`, `tests/`, existing run-scripts.
