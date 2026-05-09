#!/usr/bin/env bash
set -euo pipefail

PLIST="$HOME/Library/LaunchAgents/com.local.deepseek-responses-bridge.plist"
RUNTIME_ROOT="$HOME/.cc-switch/deepseek-responses-bridge-runtime"

launchctl bootout "gui/$(id -u)" "$PLIST" >/dev/null 2>&1 || true
rm -f "$PLIST"

echo "Uninstalled LaunchAgent: $PLIST"
echo "Runtime files left in place: $RUNTIME_ROOT"
