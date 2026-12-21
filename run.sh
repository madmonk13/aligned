#!/bin/bash
# Run one daily briefing, commit and push site/, then send the spoken script to Instapod.
# Used by the launchd job; safe to run by hand.
#   ALIGNED_PUBLISH=0  build without committing or pushing
#   ALIGNED_PODCAST=0  don't send the episode to Instapod
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
mkdir -p logs
LOG="logs/$(date +%F).log"

if ! "$DIR/.venv/bin/python" -W ignore briefing.py "$@" >> "$LOG" 2>&1; then
  echo "briefing failed; not publishing" >> "$LOG"
  osascript -e "display notification \"No report today. See $LOG\" with title \"aligned: daily run failed\"" >> "$LOG" 2>&1 || true
  exit 1
fi
# Test/maintenance modes don't produce a new report.
if [[ " $* " == *" --clusters-only "* || " $* " == *" --rebuild-site "* ]]; then
  exit 0
fi
if [[ "${ALIGNED_PUBLISH:-1}" != "0" ]]; then
  "$DIR/publish.sh" >> "$LOG" 2>&1
fi
if [[ "${ALIGNED_PODCAST:-1}" != "0" ]]; then
  "$DIR/.venv/bin/python" podcast.py >> "$LOG" 2>&1
fi
