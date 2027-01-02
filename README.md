# aligned

A daily news report built entirely on local software: ~30 outlets across
the spectrum → story clusters → left/center/right coverage + blindspots → neutral
summaries and framing comparisons from a local Ollama model.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install feedparser trafilatura numpy scikit-learn   # once
./run.sh                                   # full run, commit/push site/, send podcast; logs to logs/YYYY-MM-DD.log
.venv/bin/python briefing.py --stories 5   # quick run, output to the terminal
./install_schedule.sh 5 30                 # run daily at 5:30 (--uninstall to remove)
```

Needs Ollama running with the chat model (`qwen3.5` by default; `--model gemma4` etc.).

## Outputs (`site/`)

Open `site/index.html`. Every run rebuilds the whole site from the saved JSON, so it stays consistent.

| File | What |
|---|---|
| `index.html` | Front page: search, today's highlights (most covered, blindspots, one story's two framings), recent reports, what this is |
| `search/YYYY-MM.js` | Search text for that month's stories; the front page loads these when someone searches |
| `archive.html` | Every report by month, newest first |
| `reports/YYYY-MM-DD.html` | One report per day, with older/newer links. Re-running on the same day replaces that day |
| `reports/YYYY-MM-DD.json` | Everything structured: per story headline, `story` (2–4 paragraphs built from what outlets across the spectrum agree on, read on the page and in the podcast), `reported_by` (outlets behind its core facts), `agreed` (whether those span the spectrum), left/right framing, differences, coverage, blindspot, sources with URLs. Reports before 2027-01-02 use the older summary/background/common ground/key facts layout, which still renders |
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
- **Clustering:** with no embedding model it uses TF-IDF, which works well. `ollama pull nomic-embed-text` switches to embeddings automatically (threshold default changes from 0.80 to 0.30). Check grouping with `--clusters-only` and adjust `--threshold` (lower = stricter). A second pass joins groups whose centres are still close (`--merge`, default 0.35 with TF-IDF), so one event written about in two ways, such as obituaries and tributes, isn't listed twice; each join is logged.
- **Sports:** stories where at least half the articles come from sports sections (by URL, e.g. `/sports/`, `/nfl/`) are left out and logged. `--keep-sports` turns this off.
- **Speed:** ~60 s per story on a recent Apple Silicon machine with qwen3.5 (first story also loads the model). The default 15 stories ≈ 15–20 min. Article text is cached in `data/articles.sqlite`, and `--no-fetch` re-runs the LLM step on what's already there.
- **Blindspot:** flagged when ≥80% of left+right coverage comes from one side and the other side has ≤1 outlet (`--blindspot-share`).

## Podcast (Instapod)

After publishing, `run.sh` runs `podcast.py`, which sends that day's `script.txt` to Instapod's local
API (`POST /api/submit-text`). Instapod narrates it with its voice rotation and adds it to its feed
("Jeff's Reading List") as "aligned · <date>". The script reads straight into the stories: no
table of contents, no URLs. `speech.py` spells every number out as words, because the voice rushes or garbles long digits (`test_speech.py` checks it). A full 15-story day is about 5,000 words (~35 minutes).

- Each date is sent once; `data/podcast-sent.json` records what went out. `--force` resends.
- If Instapod isn't running, nothing is recorded and `.venv/bin/python podcast.py` sends it later.
- `ALIGNED_PODCAST=0 ./run.sh` skips it; `podcast.py --dry-run` previews; `INSTAPOD_URL` changes the server.

For a richer show later (two hosts, per-segment voices), the JSON has `stories[].story`,
`left_framing` and `right_framing` per story.

## Caveats

Small local models occasionally slip on details (e.g. a date). Cited outlets are limited to
the ones the story actually has (invented sources are filtered out), but the facts themselves aren't
verified. Paywalled sites fall back to the RSS teaser.
