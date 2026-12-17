#!/bin/bash
# Run one daily briefing, then commit and push site/. Used by the launchd job; safe to run by hand.
# Set ALIGNED_PUBLISH=0 to build without committing or pushing.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
mkdir -p logs
LOG="logs/$(date +%F).log"

if ! "$DIR/.venv/bin/python" -W ignore briefing.py "$@" >> "$LOG" 2>&1; then
  echo "briefing failed; not publishing" >> "$LOG"
  exit 1
fi
if [[ "${ALIGNED_PUBLISH:-1}" != "0" && " $* " != *" --clusters-only "* ]]; then
  "$DIR/publish.sh" >> "$LOG" 2>&1
fi
