#!/bin/bash
# Run one daily briefing. Used by the launchd job; safe to run by hand.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
mkdir -p logs
exec "$DIR/.venv/bin/python" -W ignore briefing.py "$@" >> "logs/$(date +%F).log" 2>&1
