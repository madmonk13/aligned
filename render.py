"""Render saved briefings (site/reports/*.json) into a small static site, plus a spoken script.

site/
  index.html            front page: search, today's highlights, what this is
  search/YYYY-MM.js     search text for that month's stories, loaded when someone searches
  archive.html          every report, newest first, grouped by month
  reports/DATE.html     one report per day (with newer/older links)
  reports/DATE.json     the structured briefing (source of truth)
  reports/DATE.script.txt  text written for text-to-speech
"""
import datetime as dt
import json
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIDE_LABEL = {"left": "Left", "center": "Center", "right": "Right"}
import ratings
import speech


def site_config():
    try:
        return json.loads((ROOT / "site.json").read_text())
    except FileNotFoundError:
        return {"name": "aligned", "tagline": ""}


def _nice_date(iso, weekday=True):
    d = dt.date.fromisoformat(iso)
    return d.strftime("%A, %B " if weekday else "%B ") + str(d.day) + d.strftime(", %Y")


# ---------------------------------------------------------------- shared pieces

CSS = """
:root{color-scheme:light;--bg:#fbfaf8;--fg:#1d1d1f;--muted:#6e6e73;--card:#fff;--line:#e6e4e0;--accent:#1d1d1f;
--left:#2f6fdf;--center:#8a8a8f;--right:#d8423b;--warn:#b26b00}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){color-scheme:dark;--bg:#141416;--fg:#ececef;--muted:#9a9aa1;--card:#1d1d20;--line:#2e2e33;--accent:#ececef;
--left:#5b8ff0;--center:#77777e;--right:#ec6a63;--warn:#e0a040}}
:root[data-theme=dark]{color-scheme:dark;--bg:#141416;--fg:#ececef;--muted:#9a9aa1;--card:#1d1d20;--line:#2e2e33;--accent:#ececef;
--left:#5b8ff0;--center:#77777e;--right:#ec6a63;--warn:#e0a040}
.theme{background:none;border:1px solid var(--line);border-radius:99px;color:var(--muted);font:inherit;font-size:13px;padding:3px 10px;cursor:pointer}
.theme:hover{color:var(--fg);border-color:var(--muted)}
details.srcs{margin-top:16px}
details.srcs summary{display:inline-flex;align-items:center;gap:6px;cursor:pointer;font-size:14px;font-weight:600;color:var(--fg);
padding:6px 12px;border:1px solid var(--fg);border-radius:8px;list-style:none}
details.srcs summary::-webkit-details-marker{display:none}
details.srcs summary::before{content:"▸";transition:transform .15s}
details.srcs[open] summary::before{transform:rotate(90deg)}
details.srcs summary:hover{background:var(--fg);color:var(--bg)}
details.srcs .srcgrid{margin-top:12px}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
a{color:inherit}
main{max-width:760px;margin:0 auto;padding:20px 20px 80px}
.topnav{display:flex;align-items:center;gap:18px;padding:10px 0 14px;border-bottom:1px solid var(--line);font-size:14px}
.topnav .brand{font:700 17px Georgia,serif;text-decoration:none;margin-right:auto}
.topnav a{text-decoration:none;color:var(--muted)}.topnav a:hover{color:var(--fg)}
.topnav .here{color:var(--fg);font-weight:600}
header{margin:26px 0 8px}
header h1{font:700 30px/1.2 Georgia,serif;margin:0 0 4px}
header p{margin:0;color:var(--muted)}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 22px;margin:18px 0}
.story h2{font:700 22px/1.3 Georgia,serif;margin:6px 0 12px}
.meta{font-size:13px;color:var(--muted)}
.bar{display:flex;height:22px;border-radius:6px;overflow:hidden;font-size:11px;font-weight:600;color:#fff;margin-bottom:14px}
.bar.mini{height:6px;width:72px;margin:0;flex:none;border-radius:3px}
.seg{display:flex;align-items:center;justify-content:center;white-space:nowrap}
.bar:not(.mini) .seg{min-width:34px}
.seg.left{background:var(--left)}.seg.center{background:var(--center)}.seg.right{background:var(--right)}
.tag{display:inline-block;margin-left:6px;padding:1px 8px;border-radius:99px;font-size:12px;white-space:nowrap}
.tag.blind{color:var(--warn);border:1px solid var(--warn)}
.facts{padding-left:20px}.facts li{margin:6px 0}
.cite{font-size:12px;color:var(--muted)}
.cite a{color:var(--muted);text-decoration:underline;text-decoration-color:var(--line);text-underline-offset:2px}
.cite a:hover{color:var(--fg)}
.frames{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:12px 0}
@media (max-width:600px){.frames{grid-template-columns:1fr}}
.frame{padding:10px 12px;border-radius:8px;border-left:4px solid}
.frame.left{border-color:var(--left)}.frame.right{border-color:var(--right)}
.frame h4{margin:0 0 4px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.frame p{margin:0;font-size:15px}
.diff{font-size:15px}
.ground{margin:12px 0;padding:10px 12px 10px 16px;border-radius:8px;position:relative;background:color-mix(in srgb,var(--fg) 4%,transparent)}
.ground::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;border-radius:8px 0 0 8px;background:linear-gradient(var(--left),var(--center),var(--right))}
.ground h4{margin:0 0 4px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.ground ul{margin:0;padding-left:18px}.ground li{font-size:15px;margin:2px 0}
.agreed{margin:14px 0;padding:2px 0 2px 16px;position:relative}
.agreed::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;border-radius:4px;background:var(--line)}
.agreed.span::before{background:linear-gradient(var(--left),var(--center),var(--right))}
.agreed h4{margin:0 0 6px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.agreed p{margin:0 0 10px}.agreed p.cite{font-size:13px;margin:0}
.muted{color:var(--muted)}
h3.label{margin:18px 0 6px;font-size:13px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted)}
.srcgrid{display:grid;grid-template-columns:repeat(3,1fr);gap:4px 14px;font-size:14px}
@media (max-width:600px){.srcgrid{grid-template-columns:1fr}}
.srccol h5{margin:0 0 4px;font-size:12px;color:var(--muted);font-weight:600}
.srccol ul{list-style:none;padding:0;margin:0}.srccol li{margin:0 0 7px;line-height:1.35}
.srccol a{text-decoration:none}.srccol a:hover .t{text-decoration:underline}
.srccol .o{font-weight:600;display:block}.srccol .t{color:var(--muted);font-size:13px}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px}
.dot.left{background:var(--left)}.dot.center{background:var(--center)}.dot.right{background:var(--right)}
.toc{list-style:none;padding:0;margin:0;counter-reset:t}
.toc li{display:flex;align-items:center;gap:12px;padding:9px 0;border-bottom:1px solid var(--line);counter-increment:t}
.toc li:last-child{border-bottom:0}
.toc li::before{content:counter(t);color:var(--muted);font-size:13px;width:18px;text-align:right;flex:none}
.toc a{text-decoration:none;flex:1;min-width:0}.toc a:hover{text-decoration:underline}
@media (max-width:600px){
.toc li{flex-wrap:wrap;gap:4px 10px}
.toc a{flex:1 1 calc(100% - 30px)}
.toc .n{margin-left:28px}
.card{padding:16px}
.story h2{font-size:20px}
.hero h1{font-size:34px}
.topnav{gap:12px}
}
.story,.prose{overflow-wrap:anywhere}
.toc .n{font-size:12px;color:var(--muted);white-space:nowrap}
.pager{display:flex;justify-content:space-between;margin-top:28px;font-size:14px}
.pager a{text-decoration:none;color:var(--muted)}.pager a:hover{color:var(--fg)}
.hero h1{font:700 40px/1.15 Georgia,serif;margin:0 0 8px}
.hero p.lede{font-size:19px;color:var(--muted);margin:0}
.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:0;padding:0;list-style:none}
@media (max-width:640px){.steps{grid-template-columns:1fr 1fr}}
.steps li{font-size:14px}.steps b{display:block;font-size:15px;margin-bottom:2px}
.hero{margin:34px 0 10px}
.search{margin:20px 0 0}
.search input{width:100%;font:inherit;color:var(--fg);background:var(--card);border:1px solid var(--muted);border-radius:10px;padding:11px 14px}
.search input:focus{outline:2px solid var(--left);outline-offset:1px}
.results{list-style:none;padding:0;margin:0}
.results li{padding:14px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
.results a{font:700 18px/1.3 Georgia,serif;text-decoration:none}.results a:hover{text-decoration:underline}
.results p{margin:4px 0 0;font-size:15px}
mark{background:color-mix(in srgb,var(--warn) 30%,transparent);color:inherit;border-radius:3px}
.front h2,.missed{overflow-wrap:anywhere}
.front h2{font:700 22px/1.3 Georgia,serif;margin:6px 0 12px}
.front.lead h2{font-size:27px}
.front h2 a,.missed a{text-decoration:none}.front h2 a:hover,.missed a:hover{text-decoration:underline}
.front .label{margin-top:0}
.missed{list-style:none;padding:0;margin:0}
.missed li{padding:10px 0;border-bottom:1px solid var(--line)}.missed li:last-child{border-bottom:0;padding-bottom:0}
.missed a{font-weight:600}.missed .why{font-size:14px;color:var(--muted)}
.legend{display:flex;gap:16px;font-size:13px;color:var(--muted);flex-wrap:wrap}
.btn{display:inline-block;margin-top:12px;padding:8px 14px;border-radius:8px;background:var(--accent);color:var(--bg);text-decoration:none;font-size:14px;font-weight:600}
.month h2{font:700 20px Georgia,serif;margin:28px 0 6px}
.arch{list-style:none;padding:0;margin:0}
.arch li{padding:12px 0;border-bottom:1px solid var(--line)}
.arch a.d{font-weight:600;text-decoration:none}.arch a.d:hover{text-decoration:underline}
.arch .heads{font-size:14px;color:var(--muted);margin-top:2px}
.badge{font-size:11px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--bg);background:var(--fg);border-radius:4px;padding:1px 6px;margin-left:6px}
footer{margin-top:40px;font-size:13px;color:var(--muted)}
.prose h2{font:700 21px/1.3 Georgia,serif;margin:30px 0 8px}
.prose p,.prose li{font-size:16px}.prose li{margin:5px 0}
.prose .num{display:inline-block;width:26px;height:26px;border-radius:50%;background:var(--fg);color:var(--bg);
text-align:center;font:600 14px/26px -apple-system,sans-serif;margin-right:8px;vertical-align:2px}
code{font:13px ui-monospace,Menlo,monospace;background:var(--line);padding:1px 5px;border-radius:4px}
.tablewrap{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:14px 0;border:1px solid var(--line);border-radius:10px}
table.ratings{border-collapse:collapse;width:100%;font-size:14px}
.ratings td,.ratings thead th{white-space:nowrap}
.ratings th,.ratings td{text-align:left;padding:7px 10px;border-bottom:1px solid var(--line);vertical-align:top}
.ratings thead th{font-size:12px;color:var(--muted);font-weight:600;background:var(--card);position:sticky;top:0}
.ratings tbody th{font-weight:600;white-space:nowrap}
.ratings tr:last-child th,.ratings tr:last-child td{border-bottom:0}
.ratings a{text-decoration:none}.ratings a:hover{text-decoration:underline}
.ratings .sc{display:block;font-size:12px;color:var(--muted)}
.ratings tbody th,.ratings thead th:first-child{position:sticky;left:0;background:var(--card);z-index:1;box-shadow:1px 0 0 var(--line)}
.ratings thead th:first-child{z-index:2}
.tablewrap{background:var(--card)}
"""


THEME_HEAD = "var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t;"
THEME_BTN = """(function(){var b=document.getElementById('theme'),order=['auto','light','dark'],
names={auto:'◐ Auto',light:'☀︎ Light',dark:'☾ Dark'};
function cur(){return localStorage.getItem('theme')||'auto'}
function show(){b.textContent=names[cur()];b.title='Theme: '+cur()+' (click to change)'}
b.onclick=function(){var n=order[(order.indexOf(cur())+1)%3];
if(n==='auto'){localStorage.removeItem('theme');delete document.documentElement.dataset.theme}
else{localStorage.setItem('theme',n);document.documentElement.dataset.theme=n}show()};show()})();"""


def _page(title, body, prefix, here):
    cfg = site_config()
    nav = [("index.html", "Today", "home"), ("archive.html", "Archive", "archive"), ("about.html", "About", "about")]
    links = "".join(f'<a href="{prefix}{href}" class="{"here" if key == here else ""}">{label}</a>'
                    for href, label, key in nav)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(title)}</title><style>{CSS}</style>
<script>{THEME_HEAD}</script></head>
<body><main>
<nav class="topnav"><a class="brand" href="{prefix}index.html">{escape(cfg['name'])}</a>{links}<button class="theme" id="theme" type="button">◐ Auto</button></nav>
<script>{THEME_BTN}</script>
{body}
</main></body></html>"""


def _bar(cov, mini=False):
    t = cov["total"] or 1
    segs = []
    for side in ("left", "center", "right"):
        n = cov[side]
        if n:
            label = "" if mini else f"{SIDE_LABEL[side][0]} {round(100 * n / t)}%"
            segs.append(f'<span class="seg {side}" style="flex:{n}" title="{SIDE_LABEL[side]}: {n}">{label}</span>')
    return f'<div class="bar{" mini" if mini else ""}">{"".join(segs)}</div>'


def _blind_tag(cov):
    if cov["blindspot"] == "right":
        return '<span class="tag blind">Blindspot: little right-leaning coverage</span>'
    if cov["blindspot"] == "left":
        return '<span class="tag blind">Blindspot: little left-leaning coverage</span>'
    return ""


def _a(url, text, cls=""):
    c = f' class="{cls}"' if cls else ""
    return f'<a{c} href="{escape(url)}" target="_blank" rel="noopener">{text}</a>'


# ---------------------------------------------------------------- report page

def _lede(s):
    """First paragraph of the story, for the front page."""
    return s["story"][0] if s.get("story") else s["summary"]


def _story_text(s):
    if s.get("story"):
        return " ".join(s["story"])
    return " ".join(x for x in (s["summary"], s.get("background"), *(f["fact"] for f in s["key_facts"])) if x)


def _agreed(s, url_of):
    """The story told from what outlets agree on (reports from 2027 on)."""
    paras = "".join(f"<p>{escape(p)}</p>" for p in s["story"])
    srcs = [o for o in s.get("reported_by", []) if o in url_of]
    side = {src["outlet"]: src["side"] for src in s["sources"]}
    cite = ""
    if srcs:
        cite = '<p class="cite muted">Reported by ' + ", ".join(
            f'<span class="dot {side[o]}"></span>{_a(url_of[o], escape(o))}' for o in srcs) + "</p>"
    if s.get("agreed"):
        return f'<section class="agreed span"><h4>What outlets agree on</h4>{paras}{cite}</section>'
    have = {src["side"] for src in s["sources"]}
    missing = [x for x in ("left", "right") if x not in have]
    why = (f"No {missing[0]}-leaning outlet covered this" if len(missing) == 1 else
           "Only centrist outlets covered this" if missing else
           "The outlets cited don't include both sides") + ", so it isn't labelled as agreed."
    return f'<section class="agreed"><h4>What\'s reported</h4>{paras}{cite}<p class="cite muted">{why}</p></section>'


def _story(s):
    cov = s["coverage"]
    url_of = {src["outlet"]: src["url"] for src in s["sources"]}
    facts = "".join(
        f'<li>{escape(f["fact"])} <span class="cite">— '
        + ", ".join(_a(url_of[o], escape(o)) if o in url_of else escape(o) for o in f["sources"])
        + "</span></li>" for f in s.get("key_facts", []))
    framing = ""
    for side, key in (("left", "left_framing"), ("right", "right_framing")):
        txt = s.get(key) or ""
        body = escape(txt) if txt else f'<em class="muted">No {side}-leaning coverage in today\'s sources.</em>'
        framing += f'<div class="frame {side}"><h4>How the {side} framed it</h4><p>{body}</p></div>'
    ground = "".join(
        f'<li>{escape(g["point"])} <span class="cite">— '
        + ", ".join(_a(url_of[o], escape(o)) if o in url_of else escape(o) for o in g["sources"])
        + "</span></li>" for g in s.get("common_ground", []))
    ground = (f'<div class="ground"><h4>Where outlets agree</h4><ul>{ground}</ul></div>' if ground else "")
    background = f'<p class="summary">{escape(s["background"])}</p>' if s.get("background") else ""
    diff = f'<p class="diff"><strong>What differs:</strong> {escape(s["differences"])}</p>' if s.get("differences") else ""
    cols = ""
    for side in ("left", "center", "right"):
        items = [src for src in s["sources"] if src["side"] == side]
        lis = ""
        for src in items:
            dot = f'<span class="dot {side}" title="{ratings.label(src["bias"])} ({src["bias"]:+.2f})"></span>'
            inner = f'<span class="o">{dot}{escape(src["outlet"])}</span><span class="t">{escape(src["title"])}</span>'
            lis += f"<li>{_a(src['url'], inner)}</li>"
        cols += f'<div class="srccol"><h5>{SIDE_LABEL[side]} ({len(items)})</h5><ul>{lis or "<li class=muted>None</li>"}</ul></div>'
    return f"""
<article class="card story" id="s{s['id']}">
  <div class="meta">{cov['total']} outlets · L {cov['left']} · C {cov['center']} · R {cov['right']} {_blind_tag(cov)}</div>
  <h2>{escape(s['headline'])}</h2>
  {_bar(cov)}
  {_agreed(s, url_of) if s.get("story") else f'<p class="summary">{escape(s["summary"])}</p>'}
  {background}
  {ground}
  {'<ul class="facts">' + facts + '</ul>' if facts else ''}
  <div class="frames">{framing}</div>
  {diff}
  <details class="srcs"><summary>Read the coverage · {len(s['sources'])} sources</summary>
  <div class="srcgrid">{cols}</div></details>
</article>"""


def _toc(b, href_prefix):
    return '<ol class="toc">' + "".join(
        f'<li><a href="{href_prefix}#s{s["id"]}">{escape(s["headline"])}</a>'
        + (' <span class="tag blind">Blindspot</span>' if s["coverage"]["blindspot"] else "") +
        f'<span class="n">{s["coverage"]["total"]} outlets</span>{_bar(s["coverage"], mini=True)}</li>'
        for s in b["stories"]) + "</ol>"


def report_page(b, newer=None, older=None):
    cfg = site_config()
    stories = b["stories"]
    blind = sum(1 for s in stories if s["coverage"]["blindspot"])
    pager = '<div class="pager">' + (
        f'<a href="{older}.html">← {_nice_date(older, False)}</a>' if older else "<span></span>") + (
        f'<a href="{newer}.html">{_nice_date(newer, False)} →</a>' if newer else "<span></span>") + "</div>"
    body = f"""
<header><h1>{_nice_date(b['date'])}</h1>
<p>{len(stories)} stories from {b['articles_considered']} articles across {b['outlets']} outlets{f' · {blind} blindspot' + ('s' if blind != 1 else '') if blind else ''}</p></header>
<div class="card">{_toc(b, '')}</div>
{''.join(_story(s) for s in stories)}
{pager}
<footer>Generated {escape(b['generated_at'].replace('T', ' '))} with {escape(b['model'])} (clustering: {escape(b['embed_model'])}).
Coverage is by outlet, using MBFC and Ad Fontes Media ratings (see About). Summaries are machine-written from the linked articles; check the sources before relying on a detail.
· <a href="../about.html">How this is made</a> · <a href="{b['date']}.json">JSON</a> · <a href="{b['date']}.script.txt">Podcast script</a></footer>"""
    return _page(f"{cfg['name']} · {b['date']}", body, "../", "report")


# ---------------------------------------------------------------- home + archive

SEARCH_JS = r"""(function(){
var box=document.getElementById('q'),out=document.getElementById('found'),home=document.getElementById('home'),
months=JSON.parse(box.dataset.months),files={},started=false,failed=false,LIMIT=30;
window.alignedSearch=function(month,stories){files[month]=stories;run()};
function load(){if(started)return;started=true;months.forEach(function(m){
var s=document.createElement('script');s.src='search/'+m+'.js';s.onerror=function(){failed=true;files[m]=[];run()};document.head.appendChild(s)})}
// Same-length folding, so positions in the folded text match the original.
function fold(s){return Array.from(s,function(c){var f=c.normalize('NFD')[0].toLowerCase();
return c==='\u2019'?"'":f.length===c.length?f:c}).join('')}
function esc(w){return w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')}
function at(w){return '(?<![\\p{L}\\p{N}])'+(/^u\.?s\.?$/.test(w)?'u\\.?s(?![\\p{L}\\p{N}])\\.?':esc(w))}
function marked(el,text,words){var re=new RegExp(words.map(at).join('|'),'gu'),f=fold(text),i=0,m;
while((m=re.exec(f))){el.append(text.slice(i,m.index));var k=document.createElement('mark');
k.textContent=text.slice(m.index,m.index+m[0].length);el.append(k);i=m.index+m[0].length}el.append(text.slice(i))}
function snippet(text,res){var f=fold(text),p=-1;res.forEach(function(r){var n=f.search(r);if(n>=0&&(p<0||n<p))p=n});
if(p<0)p=0;var a=p<90?0:text.indexOf(' ',p-80)+1,b=text.length<a+230?text.length:text.lastIndexOf(' ',a+230);
if(b<=p)b=Math.min(text.length,a+230);return (a?'\u2026 ':'')+text.slice(a,b)+(b<text.length?' \u2026':'')}
function run(){var q=box.value.trim();
try{history.replaceState(null,'',q?'?q='+encodeURIComponent(q):location.pathname)}catch(e){}
var words=fold(q).split(/\s+/).map(function(w){return w.replace(/^[^\p{L}\p{N}$]+|[^\p{L}\p{N}%]+$/gu,'')}).filter(Boolean);
home.hidden=!!q;out.hidden=!q;out.textContent='';if(!q)return;load();
var status=document.createElement('p');status.className='muted';status.setAttribute('role','status');out.append(status);
if(!words.length){status.textContent='Type a word to search for.';return}
var res=words.map(function(w){return new RegExp(at(w),'u')}),hits=[];
months.forEach(function(m){(files[m]||[]).forEach(function(s){
var h=fold(s.h),all=h+' '+fold(s.t);
if(res.every(function(r){return r.test(all)}))hits.push({s:s,top:res.every(function(r){return r.test(h)})})})});
hits.sort(function(a,b){return b.top-a.top||(a.s.d<b.s.d?1:a.s.d>b.s.d?-1:a.s.i-b.s.i)});
var loading=months.some(function(m){return !files[m]});
status.textContent=(hits.length?hits.length+(hits.length===1?' story':' stories')+(hits.length>LIMIT?', showing the first '+LIMIT:'')
:loading?'':'No stories match. Try fewer or shorter words.')+(loading?' Searching\u2026':'')+(failed?' Some reports could not be loaded.':'');
var ul=document.createElement('ul');ul.className='results';
hits.slice(0,LIMIT).forEach(function(x){var s=x.s,li=document.createElement('li'),a=document.createElement('a'),
d=document.createElement('div'),p=document.createElement('p');
a.href='reports/'+s.d+'.html#s'+s.i;marked(a,s.h,words);d.className='meta';
d.textContent=new Date(s.d+'T12:00').toLocaleDateString('en-US',{month:'long',day:'numeric',year:'numeric'})+' \u00b7 '+s.n+' outlets';
marked(p,snippet(s.t,res),words);li.append(d,a,p);ul.append(li)});out.append(ul)}
box.addEventListener('focus',load);box.addEventListener('input',run);
document.getElementById('sf').addEventListener('submit',function(e){e.preventDefault();run()});
var q0=new URLSearchParams(location.search).get('q');if(q0)box.value=q0;if(box.value)run();
})();"""


def search_files(briefings):
    """One small script per month, so a daily run only rewrites the current month.

    Scripts rather than JSON because they also load when the site is opened straight from disk.
    """
    months = {}
    for b in briefings:
        for s in b["stories"]:
            text = _story_text(s)
            months.setdefault(b["date"][:7], []).append(
                {"d": b["date"], "i": s["id"], "n": s["coverage"]["total"], "h": s["headline"], "t": text})
    return {m: f"alignedSearch({json.dumps(m)},{json.dumps(v, ensure_ascii=False, separators=(',', ':'))});\n"
            for m, v in months.items()}


def _topic_words(s):
    return {w for w in re.findall(r"[a-z]+", s["headline"].lower()) if len(w) > 3}


def _highlights(b):
    """A few stories, each shown for a reason; the full list stays on the daily page."""
    page = f"reports/{b['date']}.html"
    stories = b["stories"]

    def link(s):
        return f'<a href="{page}#s{s["id"]}">{escape(s["headline"])}</a>'

    head = (f'<header><h1>{_nice_date(b["date"])}</h1>'
            f'<p>{len(stories)} stories from {b["outlets"]} outlets</p></header>')
    button = f'<p><a class="btn" href="{page}">Read all {len(stories)} stories →</a></p>'
    if not stories:
        return head
    lead = max(stories, key=lambda s: s["coverage"]["total"])
    out = f"""
<section class="card front lead"><h3 class="label">Most covered · {lead['coverage']['total']} outlets</h3>
<h2>{link(lead)}</h2>{_bar(lead['coverage'])}
<p style="margin:0">{escape(_lede(lead))}</p>{f'<p style="margin:10px 0 0">{_blind_tag(lead["coverage"])}</p>' if lead['coverage']['blindspot'] else ''}</section>"""
    missed = [s for s in stories if s["coverage"]["blindspot"] and s is not lead][:3]
    if missed:
        lis = "".join(f'<li>{link(s)}<div class="why">Mostly missed by {s["coverage"]["blindspot"]}-leaning outlets · '
                      f'{s["coverage"]["total"]} outlets covered it</div></li>' for s in missed)
        out += f'<section class="card front"><h3 class="label">Blindspots</h3><ul class="missed">{lis}</ul></section>'
    # Two framings: the story both sides covered most, as evenly as possible.
    both = [s for s in stories if s is not lead and s not in missed and s.get("left_framing") and s.get("right_framing")]
    if both:
        # Prefer a different subject from the lead: two shared headline words usually means the same saga.
        lead_words = _topic_words(lead)
        s = max(both, key=lambda s: (len(_topic_words(s) & lead_words) < 2,
                                     min(s["coverage"]["left"], s["coverage"]["right"]),
                                     -abs(s["coverage"]["left"] - s["coverage"]["right"]), s["coverage"]["total"]))
        frames = "".join(f'<div class="frame {side}"><h4>How the {side} framed it</h4><p>{escape(s[side + "_framing"])}</p></div>'
                         for side in ("left", "right"))
        out += (f'<section class="card front"><h3 class="label">Same story, two framings</h3><h2>{link(s)}</h2>'
                f'<div class="frames" style="margin-bottom:0">{frames}</div></section>')
    return head + out + button


def index_page(briefings):
    cfg = site_config()
    months = sorted({b["date"][:7] for b in briefings}, reverse=True)
    search = f"""
<form class="search" id="sf" role="search"><input id="q" type="search" placeholder="Search every report"
aria-label="Search every report" autocomplete="off" data-months="{escape(json.dumps(months))}"></form>""" if briefings else ""
    hero = f"""
<section class="hero"><h1>{escape(cfg['name'])}</h1>
<p class="lede">{escape(cfg.get('tagline', ''))}</p>{search}</section>"""
    about = """
<h3 class="label" style="margin-top:34px">What this is</h3>
<div class="card" style="margin-top:8px">
  <p style="margin-top:0">Every morning this pulls the latest stories from about thirty news outlets, from left to right,
  groups articles that cover the same event, and shows how much of the coverage came from each side. A language model
  running locally tells each story from what outlets across the spectrum agree on, names the outlets
  that report it, and compares how left- and right-leaning outlets framed it. Stories one side mostly ignored are
  flagged as <b>blindspots</b>. Nothing is sent to a cloud service.</p>
  <ol class="steps">
    <li><b>Collect</b>Headlines and full text from ~30 RSS feeds.</li>
    <li><b>Group</b>Articles about the same event become one story.</li>
    <li><b>Measure</b>Left / center / right share of coverage.</li>
    <li><b>Summarise</b>The story as outlets agree on it, then how each side framed it.</li>
  </ol>
  <p style="margin:14px 0 0;font-size:14px"><a href="about.html">How it works, in detail →</a></p>
</div>"""
    if not briefings:
        return _page(cfg["name"], hero + '<p class="muted">No reports yet.</p>' + about, "", "home")
    recent = "".join(f'<li><a class="d" href="reports/{x["date"]}.html">{_nice_date(x["date"])}</a> '
                     f'<span class="muted">· {len(x["stories"])} stories</span></li>' for x in briefings[1:6])
    more = (f'<h3 class="label" style="margin-top:34px">Earlier reports</h3><ul class="arch">{recent}</ul>'
            f'<p><a href="archive.html">All reports →</a></p>') if recent else ""
    body = (f'{hero}<section id="found" hidden></section><div id="home">{_highlights(briefings[0])}{more}{about}</div>'
            f"<script>{SEARCH_JS}</script>")
    return _page(cfg["name"], body, "", "home")


def archive_page(briefings):
    cfg = site_config()
    months, body = {}, ""
    for b in briefings:
        months.setdefault(b["date"][:7], []).append(b)
    for ym, items in months.items():
        label = dt.date.fromisoformat(ym + "-01").strftime("%B %Y")
        lis = ""
        for b in items:
            blind = sum(1 for s in b["stories"] if s["coverage"]["blindspot"])
            heads = " · ".join(escape(s["headline"]) for s in b["stories"][:3])
            latest = '<span class="badge">Latest</span>' if b is briefings[0] else ""
            lis += (f'<li><a class="d" href="reports/{b["date"]}.html">{_nice_date(b["date"])}</a>{latest} '
                    f'<span class="muted">· {len(b["stories"])} stories{f" · {blind} blindspot" + ("s" if blind != 1 else "") if blind else ""}</span>'
                    f'<div class="heads">{heads}</div></li>')
        body += f'<section class="month"><h2>{label}</h2><ul class="arch">{lis}</ul></section>'
    body = (f'<header><h1>Archive</h1><p>{len(briefings)} report{"s" if len(briefings) != 1 else ""}, newest first</p></header>'
            + (body or '<p class="muted">No reports yet.</p>'))
    return _page(f"{cfg['name']} · Archive", body, "", "archive")


def _outlet_table():
    try:
        feeds = [f for f in json.loads((ROOT / "feeds.json").read_text())["feeds"] if f.get("enabled", True)]
    except FileNotFoundError:
        return "", 0
    rows = sorted((ratings.details(o) for o in {f["outlet"] for f in feeds}), key=lambda d: (d["score"], d["outlet"]))

    def cell(r, scale):
        if not r:
            return '<td class="muted">not rated</td>'
        return (f'<td><a href="{escape(r["url"])}" target="_blank" rel="noopener">{escape(r["label"])}</a>'
                f'<span class="sc">{r["score"]:+g} of ±{scale}</span></td>')
    body = "".join(
        f'<tr><th scope="row"><span class="dot {d["side"]}"></span>{escape(d["outlet"])}</th>'
        f'{cell(d["mbfc"], 10)}{cell(d["adfontes"], 42)}'
        f'<td><b>{escape(d["label"])}</b><span class="sc">{d["score"]:+.2f}</span></td></tr>'
        for d in rows)
    table = (f'<div class="tablewrap"><table class="ratings"><thead><tr><th>Outlet</th><th>Media Bias/Fact Check</th>'
             f'<th>Ad Fontes Media</th><th>Combined</th></tr></thead><tbody>{body}</tbody></table></div>')
    return table, len(rows)


def about_page(briefings):
    cfg = site_config()
    name = escape(cfg["name"])
    table, n_outlets = _outlet_table()
    model = escape(briefings[0]["model"]) if briefings else "an open-weight model"
    body = f"""
<header><h1>About {name}</h1>
<p>What this is, and exactly how each day's report is made.</p></header>
<div class="prose">
<p>{name} is a daily news report that puts coverage from across the political spectrum side by side. For each
major story it shows who covered it, what the outlets agree on, and where left- and right-leaning outlets framed it
differently. It also points out <b>blindspots</b>: stories that one side of the media mostly didn't cover.</p>
<p>The whole report is made automatically each morning by a small program. The writing is done by a language model
that runs locally on ordinary computer hardware, not by a cloud AI service, and no person edits the result.
Here is every step.</p>

<h2><span class="num">1</span>Choosing the sources</h2>
<p>The report follows {n_outlets} news outlets chosen to span the spectrum. {name} doesn't judge their bias itself.
Each outlet's lean is the average of two independent media-bias raters:</p>
<ul>
<li><a href="https://mediabiasfactcheck.com" target="_blank" rel="noopener">Media Bias/Fact Check</a> (MBFC), which scores
outlets from −10 (far left) to +10 (far right) based on wording, story choice, sourcing and editorial positions.</li>
<li><a href="https://adfontesmedia.com" target="_blank" rel="noopener">Ad Fontes Media</a>, whose panels of left-, center-
and right-leaning analysts score samples of an outlet's content from −42 to +42.</li>
</ul>
<p>The two use different scales, so each is converted to a common one before averaging. Each rater publishes where its
"center" category ends (±2 for MBFC, ±6 for Ad Fontes) and where strongly partisan begins (±8 for MBFC, ±18 for
Ad Fontes). The conversion lines those boundaries up: on the common scale, ±0.5 is the edge of center and ±2 is
strongly partisan. An outlet counts as <b>left</b> or <b>right</b> only if its average is beyond ±0.5, so it has to sit
outside the center band once both raters are combined. A score beyond ±1.25 is labeled Left or Right rather than
Lean left or Lean right. Where only one rater covers an outlet, its score is used alone.</p>
<p>These are ratings of each <i>outlet</i> as a whole. A single article can lean more or less than its outlet.
Outlets close to ±0.5 (such as NPR and ABC News) sit right on the line between center and lean left, and a
small change in either rater's score could move them. Ratings were last read from both sites on
{escape(ratings.table().get("retrieved", "—"))}. Click any rating to see the rater's own page.</p>
{table}

<h2><span class="num">2</span>Collecting the articles</h2>
<p>Each run reads every outlet's public RSS feed and keeps everything published in the previous 36 hours, usually
several hundred articles. For each one it downloads the article page and extracts the main text, dropping menus,
ads and comments. When a site is paywalled or blocks the download, the short summary from the feed is used instead.
Articles are saved locally, so nothing is downloaded twice.</p>

<h2><span class="num">3</span>Grouping articles into stories</h2>
<p>The program has to work out which articles are about the same event, even when the headlines use different
words. It turns each article (its headline, feed summary and opening paragraphs) into a list of numbers that
captures its wording, weighting the distinctive words most heavily. Articles whose numbers are close are about the
same thing. A clustering method then joins the closest articles step by step, and stops before an article would join a
group it isn't similar enough to. Coverage of one event sometimes splits in two, for example obituaries and
tributes after a death, because the two use different words. So any two groups whose overall wording is still
close are joined. This can also fold two angles on the same running story into one. Each resulting group is one
story.</p>
<p>Sports stories are left out: a story is treated as sports when at least half of its articles come from an outlet's sports section. A political story about sports, such as a bill in Congress, usually stays because most of its coverage is on news pages.</p>
<p>A story needs at least three different outlets to qualify. If one outlet ran several articles on it, only the
most representative one counts, so an outlet that publishes ten pieces doesn't count ten times. Stories are ranked
by how many outlets covered them, and the top fifteen make the report.</p>

<h2><span class="num">4</span>Measuring coverage and finding blindspots</h2>
<p>For each story the program counts outlets on the left, center and right. That count is the colored bar on
every story. It's arithmetic, not AI. A story is flagged as a blindspot when at least 80% of the partisan coverage
(left plus right) comes from one side and the other side has at most one outlet.</p>

<h2><span class="num">5</span>Writing the summaries</h2>
<p>For each story, up to eight articles are handed to a language model ({model}), running locally. The articles
are picked evenly from left, center and right so the model sees every side. It gets the first 1,500 or so characters
of each, labeled with the outlet's name and lean. It's instructed to use only those articles, never its own
background knowledge, and to write in neutral language. It returns, in a fixed format:</p>
<ul>
<li>a plain, neutral <b>headline</b>;</li>
<li>the <b>story</b> itself, built from what outlets across the spectrum agree on: usually two paragraphs, and up to four
when the articles hold enough detail. Claims that only one side reports are attributed or left to the framing;</li>
<li>the outlets that report the story's core facts;</li>
<li>how <b>left-leaning</b> and <b>right-leaning</b> outlets framed the story, and <b>what differs</b> between them;</li>
</ul>

<h2><span class="num">6</span>Checking the model's work</h2>
<p>Small models make mistakes, so the program doesn't take the output on trust. Any outlet the model cites
that isn't actually part of the story is removed. A story is labelled <b>What outlets agree on</b> only if the
outlets cited for it really span the spectrum: both left- and right-leaning outlets report its core facts. Otherwise it's labelled <b>What's reported</b>, with a note saying why.
If a side had no articles in the story, the program discards whatever the model wrote about that side's framing.
Every story links to all of its original articles, grouped by lean, so any claim can be checked at the source.</p>

<h2><span class="num">7</span>Publishing</h2>
<p>The results are saved as data and turned into these pages: today's report, the archive of past days, and this
page. A plain-text script is also written for each day, ready to be read aloud by text-to-speech. Re-running on the
same day replaces that day's report; earlier days are never changed.</p>

<h2>Limitations</h2>
<ul>
<li>Bias ratings come from two outside raters and describe whole outlets. A center outlet can run a slanted piece, and the reverse, and the two raters sometimes disagree (CBS News, for example).</li>
<li>The model can still get a detail wrong, such as a date or a figure. The summaries are a starting point, not a
replacement for the articles.</li>
<li>Paywalled outlets often contribute only their headline and teaser, so their framing is judged on less text.</li>
<li>Story grouping is based on word overlap. Occasionally two related events are merged, or one event is split.</li>
<li>"Blindspot" describes coverage among the outlets followed here, not the whole media landscape.</li>
</ul>

<h2>How {name} was built</h2>
<p>{name} is a small Python program, written with the help of an AI coding assistant. It uses open-source
libraries for reading feeds, extracting article text and grouping similar documents, and
<a href="https://ollama.com" target="_blank" rel="noopener">Ollama</a> to run an open-weight language model locally.
Each day's run takes about twenty minutes from start to finish.</p>
</div>"""
    return _page(f"{cfg['name']} · About", body, "", "about")


def build_site(site: Path):
    rdir = site / "reports"
    rdir.mkdir(parents=True, exist_ok=True)
    briefings = []
    for p in rdir.glob("*.json"):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem):
            briefings.append(json.loads(p.read_text()))
    briefings.sort(key=lambda b: b["date"], reverse=True)   # latest first everywhere
    for i, b in enumerate(briefings):
        newer = briefings[i - 1]["date"] if i > 0 else None
        older = briefings[i + 1]["date"] if i + 1 < len(briefings) else None
        (rdir / f"{b['date']}.html").write_text(report_page(b, newer, older))
    (site / "archive.html").write_text(archive_page(briefings))
    (site / "index.html").write_text(index_page(briefings))
    (site / "about.html").write_text(about_page(briefings))
    sdir = site / "search"
    sdir.mkdir(exist_ok=True)
    for month, js in search_files(briefings).items():
        (sdir / f"{month}.js").write_text(js)


# ---------------------------------------------------------------- spoken script

_ORD = ["One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
        "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
        "Eighteen", "Nineteen", "Twenty"]


def _speakable(t):
    t = re.sub(r"https?://\S+", "", t or "")
    t = re.sub(r"\s*\([^)]*\)", "", t)          # parentheticals read badly aloud
    t = t.replace("%", " percent").replace("&", " and ").replace("U.S.", "US")
    t = re.sub(r"[*_#>\[\]]", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _side_phrase(cov):
    parts = [f"{cov[s]} {'centrist' if s == 'center' else s + '-leaning'}" for s in ("left", "center", "right") if cov[s]]
    return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]


_NUM = {2: "two", 3: "three"}
_COMMON_START = {"The", "A", "An", "Both", "All", "Two", "Three", "Several", "Officials", "Authorities", "Police", "Prosecutors",
                 "Federal", "State", "Video", "Dashcam", "Footage", "Court", "Lawmakers", "Voters"}


def _lower_first(p):
    """'First, the court...' rather than 'First, The court...'; names and acronyms keep their capitals."""
    w = p.split(" ", 1)[0]
    return p[0].lower() + p[1:] if w in _COMMON_START else p


def script(b):
    """Plain text for text-to-speech (e.g. Instapod's /api/submit-text). Paragraph per beat."""
    name = site_config()["name"]
    stories = b["stories"]
    paras = [f"Good morning. This is {name} for {_nice_date(b['date'])}. "
             f"Today there are {len(stories)} stories, drawn from {b['outlets']} news outlets "
             f"across the political spectrum."]
    for i, s in enumerate(stories):
        cov = s["coverage"]
        label = _ORD[i] if i < len(_ORD) else str(i + 1)
        paras.append(f"Story {label}. {_speakable(s['headline'])}.")
        if s.get("story"):
            paras.extend(_speakable(p) for p in s["story"])
        else:
            spoken = s.get("spoken") or " ".join(x for x in (s["summary"], s.get("background")) if x)
            paras.extend(_speakable(p) for p in re.split(r"\n\s*\n", spoken) if p.strip())
        if s.get("common_ground"):
            pts = [_speakable(g["point"]).rstrip(".") + "." for g in s["common_ground"]]
            if len(pts) == 1:
                paras.append(f"Outlets across the spectrum agree on this: {pts[0]}")
            else:
                nth = ["First", "Second", "And third"] if len(pts) == 3 else ["First", "And second"]
                paras.append(f"Outlets across the spectrum agree on {_NUM[len(pts)]} points. "
                             + " ".join(f"{n}, {_lower_first(p)}" for n, p in zip(nth, pts)))
        cov_line = f"{cov['total']} outlets covered this: {_side_phrase(cov)}."
        if cov["blindspot"]:
            cov_line += f" That makes it a blindspot: {cov['blindspot']}-leaning outlets mostly passed on it."
        paras.append(cov_line)
        if s.get("left_framing") and s.get("right_framing"):
            paras.append(f"{_speakable(s['left_framing'])} {_speakable(s['right_framing'])}")
    paras.append(f"That's {name}. Links to every source are in today's written report. See you tomorrow.")
    return speech.spell_numbers("\n\n".join(paras)) + "\n"
