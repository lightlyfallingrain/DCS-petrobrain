#!/usr/bin/env bash
# Install (or --uninstall) the launchd job that runs graph-local-extract.py at 02:00 every night.
#
# Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The job extracts
# the knowledge-graph files Claude's safety filter refuses (graph-local-extract.txt) with a local
# Ollama model, inside the 02:00-09:00 window (X-B45; user, 2026-12-02: "use 02:00-09:00 window,
# it'll be free then"). If the Mac sleeps through 02:00, launchd starts the job on wake; the
# script itself exits at once outside the window, and exits without touching Ollama when no
# listed file has changed.
#
# Runs the script from the MAIN checkout (the repo root), never from a worktree, because the
# graph and its cache live in the root's graphify-out/.
#
#   .claude/scripts/install-graph-local-extract.sh            # install / reinstall
#   .claude/scripts/install-graph-local-extract.sh --uninstall
#   launchctl kickstart gui/$(id -u)/petrobrain.graph-local-extract   # run now (window still applies)

set -euo pipefail

LABEL="petrobrain.graph-local-extract"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

if [ "${1:-}" = "--uninstall" ]; then
    launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"
    echo "uninstalled $LABEL"
    exit 0
fi

# The main checkout, even when this is run from a worktree.
REPO="$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")"
PY_FILE="$REPO/graphify-out/.graphify_python"
if [ ! -s "$PY_FILE" ]; then
    echo "no $PY_FILE -- run /graph-refresh once first (it records graphify's Python)" >&2
    exit 1
fi
PY="$(cat "$PY_FILE")"
SCRIPT="$REPO/.claude/scripts/graph-local-extract.py"
[ -f "$SCRIPT" ] || { echo "no $SCRIPT in the main checkout -- merge first" >&2; exit 1; }

mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PY</string>
        <string>$SCRIPT</string>
    </array>
    <key>WorkingDirectory</key><string>$REPO</string>
    <key>StartCalendarInterval</key>
    <dict><key>Hour</key><integer>2</integer><key>Minute</key><integer>0</integer></dict>
    <key>StandardOutPath</key><string>$REPO/graphify-out/local-extract.launchd.log</string>
    <key>StandardErrorPath</key><string>$REPO/graphify-out/local-extract.launchd.log</string>
    <key>ProcessType</key><string>Background</string>
</dict>
</plist>
EOF

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
launchctl bootstrap "$DOMAIN" "$PLIST"
echo "installed $LABEL: nightly 02:00, $PY $SCRIPT"
echo "log: $REPO/graphify-out/local-extract.log"
