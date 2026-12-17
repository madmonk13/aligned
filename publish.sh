#!/bin/bash
# Commit the generated site/ and push it. Called by run.sh after a successful report.
# Only site/ is committed: any other uncommitted work in the repo is left alone.
#
#   ./publish.sh            commit + push
#   ./publish.sh --dry-run  show what would be committed and pushed, change nothing
#
# Set ALIGNED_PUBLISH=0 to skip publishing from run.sh.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"
DRY=0; [[ "${1:-}" == "--dry-run" ]] && DRY=1
log() { echo "[publish $(date +%H:%M:%S)] $*"; }

git rev-parse --git-dir >/dev/null 2>&1 || { log "not a git repo; skipping"; exit 0; }
BRANCH="$(git symbolic-ref --short HEAD 2>/dev/null)" || { log "detached HEAD; skipping"; exit 0; }

CHANGES="$(git status --porcelain -- site)"
if [[ -z "$CHANGES" ]]; then
  log "site/ unchanged; nothing to commit"
else
  DATE="$(ls site/reports/*.json 2>/dev/null | sed 's|.*/||; s|\.json$||' | sort | tail -1)"
  STORIES="$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))['stories']))" "site/reports/$DATE.json" 2>/dev/null || echo "?")"
  MSG="Daily report ${DATE:-$(date +%F)} ($STORIES stories)"
  if (( DRY )); then
    log "would commit to $BRANCH: \"$MSG\""; echo "$CHANGES"
  else
    git add -A -- site
    git commit -q -m "$MSG" -- site && log "committed: $MSG" || { log "commit failed"; exit 1; }
  fi
fi

UPSTREAM="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)" || { log "no upstream for $BRANCH; not pushing"; exit 0; }
if (( DRY )); then
  git push --dry-run 2>&1 | sed 's/^/  /'; exit 0
fi
if git push -q 2>/dev/null; then
  log "pushed to $UPSTREAM"; exit 0
fi
# Remote moved on (e.g. an edit made on GitHub): replay our commits on top and retry once.
log "push rejected; rebasing onto $UPSTREAM and retrying"
if git pull -q --rebase --autostash && git push -q; then
  log "pushed to $UPSTREAM after rebase"; exit 0
fi
git rebase --abort 2>/dev/null
log "PUSH FAILED: commits are saved locally and will go out with the next successful push"
exit 1
