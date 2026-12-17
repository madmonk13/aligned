# aligned

A daily news report built entirely on local software: ~30 outlets across
the spectrum → story clusters → left/center/right coverage + blindspots → neutral
summaries and framing comparisons from a local Ollama model.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install feedparser trafilatura numpy scikit-learn   # once
./run.sh                                   # full run + commit/push site/, logs to logs/YYYY-MM-DD.log
.venv/bin/python briefing.py --stories 5   # quick run, output to the terminal
./install_schedule.sh 5 30                 # run daily at 5:30 (--uninstall to remove)
```

Needs Ollama running with the chat model (`qwen3.5` by default; `--model gemma4` etc.).

## Outputs (`site/`)

Open `site/index.html`. Every run rebuilds the whole site from the saved JSON, so it stays consistent.

| File | What |
|---|---|
| `index.html` | Title page: what this is, today's stories as a linked table of contents, recent reports |
| `archive.html` | Every report by month, newest first |
| `reports/YYYY-MM-DD.html` | One report per day, with older/newer links. Re-running on the same day replaces that day |
| `reports/YYYY-MM-DD.json` | Everything structured: per story headline, summary, cited key facts, left/right framing, differences, a `spoken` version, coverage, blindspot, sources with URLs |
| `reports/YYYY-MM-DD.script.txt` | Plain text written for text-to-speech |

`--rebuild-site` re-renders the HTML without running the pipeline (after a design or name change).
The site name and tagline live in `site.json`. Pages follow the system light/dark setting; the
button in the top bar overrides it (Auto / Light / Dark, remembered per browser).

## Publishing

After a successful run, `run.sh` calls `publish.sh`, which commits **only** `site/` (other uncommitted
work is left alone) as "Daily report YYYY-MM-DD (N stories)" and pushes the current branch. If the
remote has moved ahead it rebases once and retries; if the push still fails (offline, auth), the commit
stays local and goes out with the next successful push. Results are in that day's log.

- `ALIGNED_PUBLISH=0 ./run.sh` builds without committing or pushing.
- `./publish.sh --dry-run` shows what would be committed and pushed.
- Pushing from the scheduled job uses the macOS keychain credentials git already has.

## Tuning

- **Outlets:** `feeds.json` (`"enabled": false` skips a feed). **Bias ratings:** `ratings.json`, from Media Bias/Fact Check and Ad Fontes Media with links to each source page; `ratings.py` converts both to one scale and averages them (method on the About page). Re-check the raters' pages now and then and update the scores.
- **Clustering:** with no embedding model it uses TF-IDF, which works well. `ollama pull nomic-embed-text` switches to embeddings automatically (threshold default changes from 0.80 to 0.30). Check grouping with `--clusters-only` and adjust `--threshold` (lower = stricter).
- **Speed:** ~50 s per story on a recent Apple Silicon machine with qwen3.5 (first story also loads the model). 20 stories ≈ 20 min. Article text is cached in `data/articles.sqlite`, and `--no-fetch` re-runs the LLM step on what's already there.
- **Blindspot:** flagged when ≥80% of left+right coverage comes from one side and the other side has ≤1 outlet (`--blindspot-share`).

## Podcast (phase 2)

`script.txt` is built to feed Instapod directly:

```bash
curl -s localhost:<instapod-port>/api/submit-text -H 'Content-Type: application/json' \
  -d "$(jq -Rs --arg t "aligned $(date +%F)" '{title:$t, text:.}' site/reports/$(date +%F).script.txt)"
```

or `article2podcast --text-file site/reports/YYYY-MM-DD.script.txt --title "..."`. For a richer show
(two hosts, per-segment voices), build from the JSON's `stories[].spoken`, `left_framing`, `right_framing`.

## Caveats

Small local models occasionally slip on details (e.g. a date). Key facts only list outlets
the story actually has (invented sources are filtered out), but the facts themselves aren't
verified. Paywalled sites fall back to the RSS teaser.
