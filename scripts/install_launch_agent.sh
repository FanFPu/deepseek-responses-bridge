#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_ROOT="$HOME/.cc-switch/deepseek-responses-bridge-runtime"
PLIST="$HOME/Library/LaunchAgents/com.local.deepseek-responses-bridge.plist"

mkdir -p "$HOME/Library/LaunchAgents"
mkdir -p "$RUNTIME_ROOT"

/usr/bin/rsync -a --delete \
  --exclude '.venv' \
  --exclude '.pytest_cache' \
  --exclude '*.egg-info' \
  --exclude '__pycache__' \
  --exclude 'bridge.log' \
  --exclude 'bridge.err.log' \
  "$ROOT/" "$RUNTIME_ROOT/"

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.local.deepseek-responses-bridge</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>${RUNTIME_ROOT}/scripts/start_bridge.sh</string>
  </array>
  <key>WorkingDirectory</key>
  <string>${RUNTIME_ROOT}</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>${RUNTIME_ROOT}/bridge.log</string>
  <key>StandardErrorPath</key>
  <string>${RUNTIME_ROOT}/bridge.err.log</string>
</dict>
</plist>
PLIST

launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl enable "gui/$(id -u)/com.local.deepseek-responses-bridge"

echo "Installed and started LaunchAgent: $PLIST"
echo "Runtime copy: $RUNTIME_ROOT"
