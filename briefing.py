#!/usr/bin/env python3
"""aligned: a daily balanced news briefing, built entirely with local software.

Pipeline: RSS feeds -> article text -> embeddings -> story clusters ->
coverage/blindspot math -> local LLM summaries -> HTML + JSON + spoken script.

    .venv/bin/python briefing.py                 # full run
    .venv/bin/python briefing.py --stories 5     # quick test
"""
import argparse
import calendar
import concurrent.futures as cf
import datetime as dt
import json
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

import feedparser
import numpy as np
import trafilatura
from sklearn.cluster import AgglomerativeClustering

import ratings
import render

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SITE = ROOT / "site"            # static site: index.html, archive.html, reports/
REPORTS = SITE / "reports"      # one .html/.json/.script.txt per day
OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"

T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:6.1f}s] {msg}", file=sys.stderr, flush=True)


def side_of(bias):
    return ratings.side(bias)


# ---------------------------------------------------------------- storage

def db_open():
    DATA.mkdir(exist_ok=True)
    db = sqlite3.connect(DATA / "articles.sqlite")
    db.execute("""CREATE TABLE IF NOT EXISTS articles(
        url TEXT PRIMARY KEY, outlet TEXT, bias INTEGER, title TEXT,
        summary TEXT, text TEXT, published REAL, fetched REAL, text_tried INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS embeddings(
        url TEXT, model TEXT, vec BLOB, PRIMARY KEY(url, model))""")
    return db


# ---------------------------------------------------------------- ingest

_TRACKING = re.compile(r"^(utm_|cmpid|cmp|ocid|smid|taid|ref|mod|traffic_source|dicbo)", re.I)


def clean_url(u):
    s = urlsplit(u.strip())
    q = [(k, v) for k, v in parse_qsl(s.query) if not _TRACKING.match(k)]
    return urlunsplit((s.scheme, s.netloc.lower(), s.path, urlencode(q), ""))


def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = re.sub(r"&nbsp;|&#160;", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_feeds():
    cfg = json.loads((ROOT / "feeds.json").read_text())
    return [f for f in cfg["feeds"] if f.get("enabled", True)]


def fetch_feed(feed, since):
    try:
        d = feedparser.parse(feed["url"], agent=UA)
    except Exception as e:  # noqa: BLE001
        return feed, [], str(e)
    out = []
    for e in d.entries:
        link = e.get("link")
        title = strip_html(e.get("title", ""))
        if not link or not title:
            continue
        ts = e.get("published_parsed") or e.get("updated_parsed")
        published = calendar.timegm(ts) if ts else time.time()
        if published < since:
            continue
        out.append({
            "url": clean_url(link), "outlet": feed["outlet"], "bias": ratings.score(feed["outlet"]),
            "title": title, "summary": strip_html(e.get("summary", ""))[:2000],
            "published": published,
        })
    return feed, out, None if d.entries else f"no entries (status {d.get('status')})"


def fetch_text(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read(3_000_000).decode("utf-8", errors="ignore")
        text = trafilatura.extract(raw, include_comments=False, include_tables=False, favor_precision=True)
        return text if text and len(text) > 300 else None
    except Exception:  # noqa: BLE001
        return None


def ingest(db, hours, skip_text):
    since = time.time() - hours * 3600
    feeds = load_feeds()
    log(f"fetching {len(feeds)} feeds")
    new = 0
    with cf.ThreadPoolExecutor(12) as ex:
        for feed, items, err in ex.map(lambda f: fetch_feed(f, since), feeds):
            if err:
                log(f"  ! {feed['outlet']}: {err}")
            for a in items:
                cur = db.execute(
                    "INSERT OR IGNORE INTO articles(url,outlet,bias,title,summary,published,fetched) VALUES(?,?,?,?,?,?,?)",
                    (a["url"], a["outlet"], a["bias"], a["title"], a["summary"], a["published"], time.time()))
                new += cur.rowcount
    db.commit()
    log(f"  {new} new articles")

    if skip_text:
        return
    todo = [r[0] for r in db.execute(
        "SELECT url FROM articles WHERE text IS NULL AND text_tried=0 AND published>=?", (since,))]
    if not todo:
        return
    log(f"extracting full text for {len(todo)} articles")
    with cf.ThreadPoolExecutor(10) as ex:
        for url, text in zip(todo, ex.map(fetch_text, todo)):
            db.execute("UPDATE articles SET text=?, text_tried=1 WHERE url=?", (text, url))
    db.commit()
    got = sum(1 for (t,) in db.execute(
        f"SELECT text FROM articles WHERE url IN ({','.join('?' * len(todo))})", todo) if t)
    log(f"  got text for {got}/{len(todo)} (the rest fall back to the RSS summary)")


def window(db, hours):
    since = time.time() - hours * 3600
    rows = db.execute(
        "SELECT url,outlet,bias,title,summary,text,published FROM articles WHERE published>=? ORDER BY published DESC",
        (since,)).fetchall()
    keys = ["url", "outlet", "bias", "title", "summary", "text", "published"]
    arts, seen = [], set()
    for r in rows:
        a = dict(zip(keys, r))
        a["bias"] = ratings.score(a["outlet"])  # always the current ratings, not what was stored
        k = (a["outlet"], a["title"].lower())  # same story in two feeds of one outlet
        if k not in seen:
            seen.add(k)
            arts.append(a)
    return arts


# ---------------------------------------------------------------- ollama

def ollama(path, payload, timeout=900):
    req = urllib.request.Request(f"{OLLAMA}{path}", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def ollama_models():
    for attempt in range(6):  # Ollama may still be starting right after the machine wakes
        try:
            with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=30) as r:
                return {m["name"] for m in json.loads(r.read())["models"]}
        except Exception as e:  # noqa: BLE001
            err = e
            log(f"waiting for Ollama ({e})")
            time.sleep(20)
    sys.exit(f"Can't reach Ollama at {OLLAMA} ({err}). Start the Ollama app or `ollama serve`.")


def has_model(models, name):
    return name in models or f"{name}:latest" in models


# ---------------------------------------------------------------- clustering

def embed_text(a):
    body = a["summary"] or (a["text"] or "")[:600]
    return f"{a['title']}. {body}"[:1500]


def vectors(db, arts, embed_model):
    """Unit-length vectors: Ollama embeddings if the model is installed, else TF-IDF."""
    if embed_model:
        cached = {u: np.frombuffer(v, dtype=np.float32) for u, v in db.execute(
            "SELECT url, vec FROM embeddings WHERE model=?", (embed_model,))}
        todo = [a for a in arts if a["url"] not in cached]
        if todo:
            log(f"embedding {len(todo)} articles with {embed_model}")
        for i in range(0, len(todo), 64):
            batch = todo[i:i + 64]
            res = ollama("/api/embed", {"model": embed_model, "input": [embed_text(a) for a in batch]})
            for a, v in zip(batch, res["embeddings"]):
                vec = np.asarray(v, dtype=np.float32)
                cached[a["url"]] = vec
                db.execute("INSERT OR REPLACE INTO embeddings VALUES(?,?,?)", (a["url"], embed_model, vec.tobytes()))
        db.commit()
        X = np.stack([cached[a["url"]] for a in arts])
    else:
        from sklearn.feature_extraction.text import TfidfVectorizer
        docs = [f"{a['title']} {a['title']} {a['summary']} {(a['text'] or '')[:1200]}" for a in arts]
        X = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=2, max_df=0.3,
                            sublinear_tf=True).fit_transform(docs).toarray()
    n = np.linalg.norm(X, axis=1, keepdims=True)
    return X / np.where(n == 0, 1, n)


def _merge_related(groups, arts, X, min_sim, min_outlets):
    """Join groups covering the same event in different words (obituaries and tributes, say).

    Word-level clustering can split one story in two; their centres stay close, though. Measured on
    saved reports with TF-IDF: same-event pairs scored 0.40-0.56, different stories 0.29 or lower.
    """
    big = [g for g in groups if len({outlet for outlet, _ in g}) >= min_outlets]
    rest = [g for g in groups if g not in big]

    def centre(g):
        c = X[[i for _, i in g]].mean(axis=0)
        return c / (np.linalg.norm(c) or 1)
    while len(big) > 1:
        C = np.array([centre(g) for g in big])
        M = C @ C.T
        np.fill_diagonal(M, -1)
        i, j = np.unravel_index(np.argmax(M), M.shape)
        if M[i, j] < min_sim:
            break
        log(f"  merged ({M[i, j]:.2f}): {arts[big[i][0][1]]['title'][:60]!r} + {arts[big[j][0][1]]['title'][:60]!r}")
        big[i] = big[i] + big[j]
        del big[j]
    return big + rest


def cluster(arts, X, threshold, merge=None, min_outlets=3):
    # An article sharing no words with any other (a bare "A poem" teaser) has an all-zero vector.
    # It can't match a story, and cosine clustering refuses to run with one present.
    usable = np.linalg.norm(X, axis=1) > 0
    if not usable.all():
        log(f"  leaving out {int((~usable).sum())} article(s) with nothing to compare")
        arts, X = [a for a, ok in zip(arts, usable) if ok], X[usable]
    labels = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average",
                                     distance_threshold=threshold).fit_predict(X)
    groups = {}
    for i, (a, lab) in enumerate(zip(arts, labels)):
        groups.setdefault(lab, []).append((a["outlet"], i))
    groups = list(groups.values())
    if merge:
        groups = _merge_related(groups, arts, X, merge, min_outlets)
    stories = []
    for g in groups:
        members = [(arts[i], X[i]) for _, i in g]
        # one article per outlet: the one closest to the cluster centre, preferring full text
        centre = np.mean([v for _, v in members], axis=0)
        by_outlet = {}
        for a, v in members:
            score = float(v @ centre) + (0.05 if a["text"] else 0)
            if a["outlet"] not in by_outlet or score > by_outlet[a["outlet"]][0]:
                by_outlet[a["outlet"]] = (score, a)
        stories.append([a for _, a in sorted(by_outlet.values(), key=lambda t: -t[0])])
    return stories


# Outlets file sports under paths like /sports/, /nfl/ or Fox's /outkick-sports/.
SPORTS_PATH = re.compile(
    r"/(?:outkick-)?(?:sports?|nfl|nba|mlb|nhl|wnba|mls|ncaa[a-z]*|college-?football|cfp|soccer|football|basketball|"
    r"baseball|hockey|golf|tennis|olympics|boxing|mma|ufc|f1|formula-?1|cricket|rugby)/", re.I)   # a whole folder, not a word in a slug


def is_sports(story):
    """At least half its articles come from sports sections. A bill about college sports, covered mostly
    on politics pages, stays."""
    hits = sum(bool(SPORTS_PATH.search(urlsplit(a["url"]).path)) for a in story)
    return hits * 2 >= len(story)


def coverage(articles, blind_share):
    c = {"left": 0, "center": 0, "right": 0}
    for a in articles:
        c[side_of(a["bias"])] += 1
    total = sum(c.values())
    blindspot = None
    lr = c["left"] + c["right"]
    if lr >= 3:
        if c["left"] / lr >= blind_share and c["right"] <= 1:
            blindspot = "right"   # right-leaning readers mostly didn't see this
        elif c["right"] / lr >= blind_share and c["left"] <= 1:
            blindspot = "left"
    return {**c, "total": total, "blindspot": blindspot}


# ---------------------------------------------------------------- summarising

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "summary": {"type": "string"},
        "background": {"type": "string"},
        "common_ground": {"type": "array", "items": {
            "type": "object",
            "properties": {"point": {"type": "string"}, "sources": {"type": "array", "items": {"type": "string"}}},
            "required": ["point", "sources"]}},
        "key_facts": {"type": "array", "items": {
            "type": "object",
            "properties": {"fact": {"type": "string"}, "sources": {"type": "array", "items": {"type": "string"}}},
            "required": ["fact", "sources"]}},
        "left_framing": {"type": "string"},
        "right_framing": {"type": "string"},
        "differences": {"type": "string"},
        "spoken": {"type": "string"},
    },
    "required": ["headline", "summary", "background", "common_ground", "key_facts", "left_framing", "right_framing", "differences", "spoken"],
}

SYSTEM = """You are a careful, strictly neutral news editor. You write a briefing on ONE news story from the articles provided.
Rules:
- Use ONLY information in the provided articles. Never add facts, numbers, names or dates from memory.
- headline: a plain, neutral headline (no loaded words, no clickbait), under 15 words.
- summary: 3-4 sentences on what happened, in neutral language.
- background: a second paragraph of 2-4 sentences adding detail the summary had no room for: how it came about, who is involved, what happens next, figures or reactions reported in the articles. Write "" only if the articles contain nothing more.
- common_ground: 0-3 points that outlets across the spectrum agree on, meaning left-leaning, centrist and right-leaning outlets all report or accept them (as many sides as are present). Each lists in "sources" the exact outlet names that report it, and must include outlets from at least two different leanings. Prefer the core undisputed facts or shared conclusions. Return [] if outlets disagree on the basics or only one side covered it.
- key_facts: 3-5 concrete facts. Each lists in "sources" the exact outlet names (as given) that report it.
- left_framing / right_framing: 1-2 sentences on what left-leaning (or right-leaning) outlets emphasised, their tone and word choice. Write "" if that side has no articles.
- differences: 1-2 sentences on what one side reports or stresses that the other leaves out. "" if there is nothing notable.
- spoken: the story retold for a news podcast, 6-9 sentences in one or two paragraphs (separate paragraphs with a blank line), covering both the summary and the background, written for the ear: no URLs, no parentheses, no bullet points, no abbreviations a reader would stumble on. Mention which kinds of outlets framed it differently if relevant.
Return JSON only."""


def pick_for_prompt(articles, n):
    """Round-robin across left/center/right so the model sees every side."""
    pools = {"left": [], "center": [], "right": []}
    for a in articles:
        pools[side_of(a["bias"])].append(a)
    out = []
    while len(out) < n and any(pools.values()):
        for s in ("left", "center", "right"):
            if pools[s] and len(out) < n:
                out.append(pools[s].pop(0))
    return out




def summarise(articles, model, per_story, excerpt_chars):
    chosen = pick_for_prompt(articles, per_story)
    parts = []
    for i, a in enumerate(chosen, 1):
        body = (a["text"] or a["summary"] or "")[:excerpt_chars]
        parts.append(f"[{i}] Outlet: {a['outlet']} (leaning: {ratings.label(a['bias']).lower()})\nTitle: {a['title']}\n{body}")
    prompt = "Articles about one story:\n\n" + "\n\n---\n\n".join(parts)
    payload = {
        "model": model, "stream": False, "think": False, "format": SCHEMA,
        "options": {"temperature": 0.2, "num_ctx": 16384},
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
    }
    for attempt in range(2):
        try:
            res = ollama("/api/chat", payload)
            content = res["message"]["content"]
            m = re.search(r"\{.*\}", content, re.S)
            data = json.loads(m.group(0) if m else content)
            break
        except (json.JSONDecodeError, KeyError, AttributeError, urllib.error.URLError) as e:
            if attempt:
                raise
            log(f"    retrying ({e.__class__.__name__})")
            payload.pop("format")  # some runners reject schemas; fall back to plain JSON prompting
    # Guard rails: only real outlets as sources; no framing for a side with no coverage.
    outlets = {a["outlet"] for a in articles}
    facts = []
    for f in data.get("key_facts", []):
        srcs = [s for s in f.get("sources", []) if s in outlets]
        if f.get("fact") and srcs:
            facts.append({"fact": f["fact"].strip(), "sources": srcs})
    data["key_facts"] = facts
    # Common ground must really span the spectrum: cited outlets from every partisan side present
    # in the story, and at least two leanings overall.
    side_by_outlet = {a["outlet"]: side_of(a["bias"]) for a in articles}
    present = {side_by_outlet[o] for o in outlets} & {"left", "right"}
    ground = []
    for g in data.get("common_ground", []):
        srcs = [s for s in g.get("sources", []) if s in outlets]
        sides_cited = {side_by_outlet[s] for s in srcs}
        if g.get("point") and len(sides_cited) >= 2 and present <= sides_cited:
            ground.append({"point": g["point"].strip(), "sources": srcs})
    data["common_ground"] = ground
    data["background"] = (data.get("background") or "").strip()
    sides = {side_of(a["bias"]) for a in chosen}
    if "left" not in sides:
        data["left_framing"] = ""
    if "right" not in sides:
        data["right_framing"] = ""
    data["prompt_tokens"] = res.get("prompt_eval_count")
    data["output_tokens"] = res.get("eval_count")
    return data


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=os.environ.get("BRIEFING_MODEL", "qwen3.5"), help="Ollama chat model")
    ap.add_argument("--embed-model", default=os.environ.get("BRIEFING_EMBED_MODEL", "nomic-embed-text"),
                    help="Ollama embedding model; falls back to TF-IDF if not installed")
    ap.add_argument("--hours", type=float, default=36, help="Look-back window")
    ap.add_argument("--stories", type=int, default=15, help="Stories to summarise")
    ap.add_argument("--min-outlets", type=int, default=3, help="Minimum distinct outlets for a story")
    ap.add_argument("--threshold", type=float, help="Cluster cosine-distance cut-off (default: 0.30 embeddings, 0.80 TF-IDF)")
    ap.add_argument("--per-story", type=int, default=8, help="Articles per story shown to the LLM")
    ap.add_argument("--excerpt-chars", type=int, default=1500, help="Characters of each article shown to the LLM")
    ap.add_argument("--blindspot-share", type=float, default=0.8, help="One side's share of L+R coverage to flag a blindspot")
    ap.add_argument("--no-fetch", action="store_true", help="Skip RSS/network; reuse what's in the database")
    ap.add_argument("--no-text", action="store_true", help="Don't download full articles (faster, thinner summaries)")
    ap.add_argument("--merge", type=float,
                    help="Join story groups whose centres are at least this similar (default: 0.35 TF-IDF, off with embeddings)")
    ap.add_argument("--keep-sports", action="store_true", help="Don't leave out sports stories")
    ap.add_argument("--clusters-only", action="store_true", help="Print clusters and stop (for tuning --threshold)")
    ap.add_argument("--date", default=dt.date.today().isoformat(), help="Report date label (YYYY-MM-DD)")
    ap.add_argument("--rebuild-site", action="store_true", help="Only re-render the site from saved reports/*.json")
    args = ap.parse_args()

    if args.rebuild_site:
        render.build_site(SITE)
        log(f"site rebuilt: {SITE / 'index.html'}")
        return

    db = db_open()
    if not args.no_fetch:
        ingest(db, args.hours, args.no_text)
    arts = window(db, args.hours)
    if len(arts) < 10:
        sys.exit(f"Only {len(arts)} articles in the last {args.hours}h; nothing to do.")

    models = ollama_models()
    embed_model = args.embed_model if has_model(models, args.embed_model) else None
    if not embed_model:
        log(f"embedding model '{args.embed_model}' not installed; using TF-IDF (run `ollama pull {args.embed_model}` for better clustering)")
    if not has_model(models, args.model) and not args.clusters_only:
        sys.exit(f"Chat model '{args.model}' not installed. Installed: {', '.join(sorted(models))}")
    threshold = args.threshold or (0.30 if embed_model else 0.80)

    log(f"clustering {len(arts)} articles (threshold {threshold})")
    X = vectors(db, arts, embed_model)
    merge = args.merge if args.merge is not None else (None if embed_model else 0.35)
    stories = [s for s in cluster(arts, X, threshold, merge, args.min_outlets) if len(s) >= args.min_outlets]
    if not args.keep_sports:
        sports = [s for s in stories if is_sports(s)]
        for s in sports:
            log(f"  leaving out sports story: {s[0]['title'][:70]!r}")
        stories = [s for s in stories if not is_sports(s)]
    stories.sort(key=lambda s: (-len(s), -max(a["published"] for a in s)))
    log(f"  {len(stories)} stories covered by {args.min_outlets}+ outlets")

    if args.clusters_only:
        for s in stories[:40]:
            cov = coverage(s, args.blindspot_share)
            print(f"\n## {len(s)} outlets  L{cov['left']} C{cov['center']} R{cov['right']}  blindspot={cov['blindspot']}")
            for a in s:
                print(f"   [{ratings.label(a['bias']):>10}] {a['outlet']}: {a['title'][:100]}")
        return

    out_stories = []
    for i, s in enumerate(stories[:args.stories], 1):
        cov = coverage(s, args.blindspot_share)
        log(f"[{i}/{min(len(stories), args.stories)}] {len(s)} outlets: {s[0]['title'][:70]}")
        t = time.time()
        try:
            llm = summarise(s, args.model, args.per_story, args.excerpt_chars)
        except Exception as e:  # noqa: BLE001
            log(f"    skipped: {e}")
            continue
        log(f"    {time.time() - t:.0f}s, {llm.pop('prompt_tokens')} in / {llm.pop('output_tokens')} out")
        out_stories.append({
            "id": i, **llm, "coverage": cov,
            "first_seen": min(a["published"] for a in s),
            "sources": [{"outlet": a["outlet"], "bias": a["bias"], "side": side_of(a["bias"]),
                         "title": a["title"], "url": a["url"], "published": a["published"]} for a in s],
        })

    briefing = {
        "date": args.date,
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "model": args.model, "embed_model": embed_model or "tfidf",
        "articles_considered": len(arts), "outlets": len({a["outlet"] for a in arts}),
        "stories": out_stories,
    }
    REPORTS.mkdir(parents=True, exist_ok=True)
    # Same-day re-runs overwrite that day's report; earlier days stay archived.
    (REPORTS / f"{args.date}.json").write_text(json.dumps(briefing, indent=2))
    (REPORTS / f"{args.date}.script.txt").write_text(render.script(briefing))
    render.build_site(SITE)
    log(f"done: {SITE / 'index.html'} (report: reports/{args.date}.html)")


if __name__ == "__main__":
    main()
