#!/bin/bash
# Install (or remove with --uninstall) a LaunchAgent that runs the briefing daily.
# Usage: ./install_schedule.sh [HOUR] [MINUTE]     default 5:30
# If the computer is asleep at that time, launchd runs it on the next wake.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
LABEL="local.aligned"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
if [[ "${1:-}" == "--uninstall" ]]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"; echo "Removed $LABEL"; exit 0
fi
HOUR="${1:-5}"; MINUTE="${2:-30}"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$DIR/run.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>$HOUR</integer><key>Minute</key><integer>$MINUTE</integer></dict>
  <key>StandardErrorPath</key><string>$DIR/logs/launchd.err</string>
</dict></plist>
PL
mkdir -p "$DIR/logs"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Scheduled daily at $(printf %02d:%02d "$HOUR" "$MINUTE"). Run now with: launchctl kickstart gui/$(id -u)/$LABEL"
