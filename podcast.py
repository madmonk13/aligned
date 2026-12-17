#!/usr/bin/env python3
"""Send a day's spoken script to Instapod as a podcast episode.

Posts site/reports/DATE.script.txt to Instapod's local API (POST /api/submit-text),
which narrates it with the voice rotation and adds it to the feed. Each date is sent
only once (recorded in data/podcast-sent.json) so re-runs don't create duplicates.

    .venv/bin/python podcast.py              # today's script
    .venv/bin/python podcast.py --dry-run    # show what would be sent
    .venv/bin/python podcast.py --force      # send again even if already sent

INSTAPOD_URL overrides the server (default http://localhost:8090).
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SENT = ROOT / "data" / "podcast-sent.json"
INSTAPOD = os.environ.get("INSTAPOD_URL", "http://localhost:8090").rstrip("/")


def log(msg):
    print(f"[podcast {dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def episode_title(date):
    try:
        name = json.loads((ROOT / "site.json").read_text())["name"]
    except (OSError, KeyError, ValueError):
        name = "aligned"
    d = dt.date.fromisoformat(date)
    return f"{name} · {d:%A, %B} {d.day}, {d.year}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--force", action="store_true", help="Send even if this date was already sent")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    script = ROOT / "site" / "reports" / f"{args.date}.script.txt"
    if not script.exists():
        log(f"no script for {args.date}; nothing to send")
        return 0
    text = script.read_text().strip()
    title = episode_title(args.date)

    sent = json.loads(SENT.read_text()) if SENT.exists() else {}
    if args.date in sent and not args.force:
        log(f"{args.date} already sent (job {sent[args.date].get('job')}); use --force to send again")
        return 0

    words = len(text.split())
    if args.dry_run:
        log(f'would send "{title}": {words:,} words (~{words / 150:.0f} min) to {INSTAPOD}/api/submit-text')
        return 0

    req = urllib.request.Request(f"{INSTAPOD}/api/submit-text",
                                 data=json.dumps({"title": title, "text": text}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        log(f"Instapod refused it: HTTP {e.code} {e.read()[:200]!r}")
        return 1
    except (urllib.error.URLError, OSError) as e:
        log(f"can't reach Instapod at {INSTAPOD} ({e}); run podcast.py later to send it")
        return 1

    sent[args.date] = {"job": res.get("id"), "title": title, "words": words,
                       "sent_at": dt.datetime.now().isoformat(timespec="seconds")}
    SENT.parent.mkdir(exist_ok=True)
    SENT.write_text(json.dumps(sent, indent=2) + "\n")
    log(f'queued "{title}" as Instapod job {res.get("id")} ({words:,} words, ~{words / 150:.0f} min)')
    return 0


if __name__ == "__main__":
    sys.exit(main())
