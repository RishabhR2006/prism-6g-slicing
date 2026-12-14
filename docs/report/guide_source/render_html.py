# -*- coding: utf-8 -*-
"""Renders the same study-guide blocks to a standalone HTML page for publishing as an artifact."""
import html
import re
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guide_part1 import PART1
from guide_part2a import PART2A
from guide_part2b import PART2B
from guide_part3 import PART3

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PRISM_Complete_Study_Guide.html")
BLOCKS = PART1 + PART2A + PART2B + PART3


def inline(t):
    t = html.escape(t)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:40]


body, toc = [], []
for b in BLOCKS:
    k = b[0]
    if k == "h1":
        s = slug(b[1])
        toc.append(f'<li class="t1"><a href="#{s}">{inline(b[1])}</a></li>')
        body.append(f'<h2 id="{s}" class="part">{inline(b[1])}</h2>')
    elif k == "h2":
        s = slug(b[1])
        num, _, rest = b[1].partition(". ")
        label = f'<span class="num">{html.escape(num)}</span>' if num.isdigit() else ""
        toc.append(f'<li class="t2"><a href="#{s}">{inline(b[1])}</a></li>')
        body.append(f'<h3 id="{s}">{label}{inline(rest if num.isdigit() else b[1])}</h3>')
    elif k == "h3":
        body.append(f"<h4>{inline(b[1])}</h4>")
    elif k == "p":
        body.append(f"<p>{inline(b[1])}</p>")
    elif k == "bullets":
        body.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in b[1]) + "</ul>")
    elif k == "numbers":
        body.append("<ol>" + "".join(f"<li>{inline(i)}</li>" for i in b[1]) + "</ol>")
    elif k == "table":
        rows = b[1]
        head = "".join(f"<th>{inline(c)}</th>" for c in rows[0])
        trs = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
        body.append(f'<div class="tw"><table><thead><tr>{head}</tr></thead><tbody>{trs}</tbody></table></div>')
    elif k == "note":
        body.append(f'<aside class="note"><span class="lab">Note</span><p>{inline(b[1])}</p></aside>')
    elif k == "key":
        body.append(f'<aside class="key"><span class="lab">Key point</span><p>{inline(b[1])}</p></aside>')
    elif k == "code":
        body.append(f"<pre><code>{html.escape(b[1])}</code></pre>")

PAGE = """<title>PRISM Field Guide</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;600&family=IBM+Plex+Sans:wght@400;600&family=IBM+Plex+Serif:wght@600;700&display=swap">
<style>
/* Layout: one reading column (~72ch) under a sticky bar, with a collapsible contents list;
   tables and code scroll inside their own containers. */
:root{
  --bg:#FFFFFF; --panel:#F3F6F6; --ink:#16232B; --muted:#5C6E77; --line:#DCE5E6;
  --accent:#0C7C70; --accent-soft:#E2F1EE; --warn-soft:#FBF0DA; --warn-line:#C08A1E;
  --display:"IBM Plex Serif",Cambria,Georgia,serif;
  --sans:"IBM Plex Sans","Segoe UI",system-ui,sans-serif;
  --mono:"IBM Plex Mono",Consolas,monospace;
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --bg:#0F1618; --panel:#172226; --ink:#E6EDEE; --muted:#9DB0B6; --line:#27363B;
  --accent:#49C9B8; --accent-soft:#12302C; --warn-soft:#2E2512; --warn-line:#D8A83C;
  color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#0F1618; --panel:#172226; --ink:#E6EDEE; --muted:#9DB0B6; --line:#27363B;
  --accent:#49C9B8; --accent-soft:#12302C; --warn-soft:#2E2512; --warn-line:#D8A83C;
  color-scheme:dark}
*{box-sizing:border-box}
body{background:var(--bg);color:var(--ink);font-family:var(--sans);font-size:16px;line-height:1.62;
  padding-inline:16px;padding-block:0 64px;margin:0}
.bar{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--bg);
  border-bottom:1px solid var(--line);margin-inline:-16px;padding:10px 16px;
  display:flex;gap:12px;align-items:baseline;flex-wrap:wrap}
.bar b{font-family:var(--display);font-size:17px}
.bar span{color:var(--muted);font-size:13px}
.wrap{max-width:74ch;margin:0 auto}
header.hero{padding-block:40px 20px;border-bottom:1px solid var(--line);margin-bottom:8px}
h1{font-family:var(--display);font-weight:700;font-size:clamp(30px,5vw,42px);line-height:1.1;margin:0 0 12px;text-wrap:balance}
.sub{color:var(--muted);font-size:17px;margin:0 0 18px}
.meta{display:flex;flex-wrap:wrap;gap:8px}
.chip{font-family:var(--mono);font-size:11.5px;letter-spacing:.02em;border:1px solid var(--line);
  border-radius:999px;padding:3px 10px;color:var(--muted)}
nav.toc{background:var(--panel);border-radius:10px;padding:16px 18px;margin:26px 0 8px}
nav.toc h2{font-family:var(--display);font-size:15px;margin:0 0 10px}
nav.toc ul{list-style:none;margin:0;padding:0;columns:2;column-gap:26px}
@media (max-width:640px){nav.toc ul{columns:1}}
nav.toc li{break-inside:avoid;margin:2px 0}
nav.toc a{color:var(--ink);text-decoration:none;font-size:13.5px}
nav.toc a:hover{color:var(--accent);text-decoration:underline}
nav.toc li.t1 a{font-family:var(--display);font-weight:700;font-size:14.5px;color:var(--accent)}
nav.toc li.t1{margin-top:10px}
h2.part{font-family:var(--display);font-size:clamp(23px,3.4vw,30px);margin:52px 0 6px;
  padding-top:22px;border-top:1px solid var(--line);text-wrap:balance}
h3{font-family:var(--display);font-size:21px;margin:34px 0 8px;text-wrap:balance;scroll-margin-top:64px}
h3 .num{font-family:var(--mono);font-size:13px;color:var(--accent);margin-right:10px;vertical-align:2px}
h4{font-family:var(--sans);font-weight:600;font-size:16px;margin:22px 0 6px;color:var(--accent)}
p{margin:0 0 12px}
ul,ol{margin:0 0 14px;padding-left:22px}
li{margin:0 0 7px}
strong{font-weight:600}
.tw{overflow-x:auto;margin:0 0 18px;border:1px solid var(--line);border-radius:8px}
table{border-collapse:collapse;width:100%;min-width:480px;font-size:14px}
th,td{text-align:left;vertical-align:top;padding:9px 12px;border-bottom:1px solid var(--line)}
thead th{background:var(--panel);font-weight:600;font-size:13px;letter-spacing:.01em}
tbody tr:last-child td{border-bottom:0}
td:first-child{font-weight:600}
aside{border-radius:8px;padding:14px 16px;margin:0 0 18px}
aside p{margin:0}
aside .lab{display:block;font-family:var(--mono);font-size:11px;letter-spacing:.08em;
  text-transform:uppercase;margin-bottom:5px}
.note{background:var(--accent-soft)}
.note .lab{color:var(--accent)}
.key{background:var(--warn-soft)}
.key .lab{color:var(--warn-line)}
pre{background:var(--panel);border-radius:8px;padding:12px 14px;overflow-x:auto;margin:0 0 18px}
code{font-family:var(--mono);font-size:13px}
footer{margin-top:48px;padding-top:18px;border-top:1px solid var(--line);color:var(--muted);font-size:13px}
</style>

<div class="bar"><b>PRISM Field Guide</b><span>Plain English first, then the engineering</span></div>
<div class="wrap">
<header class="hero">
  <h1>Everything behind AI-driven network slicing in 6G</h1>
  <p class="sub">One document for the whole field and for this project: what a mobile network is, what
  a slice promises, what 3GPP actually specifies, how the machine learning is evaluated, and exactly
  what PRISM does, and why the project exists at all — written twice, first without jargon and then with it.</p>
  <div class="meta">
    <span class="chip">Updated 14 Dec 2026</span><span class="chip">~14,700 words</span>
    <span class="chip">Part 1 · plain English</span><span class="chip">Part 2 · technical</span>
    <span class="chip">Part 3 · why &amp; how, both ways</span><span class="chip">measured on ns-3</span>
  </div>
</header>
<nav class="toc"><h2>Contents</h2><ul>__TOC__</ul></nav>
__BODY__
<footer>Companion to the PRISM v1 results (30 ns-3 runs, 120 s each), the v1.1 eight-seed test (32 runs)
and the v2 multi-cell package.
Every PRISM figure quoted here was measured in simulation; provisional numbers are labelled where
they appear.</footer>
</div>
"""

open(OUT, "w", encoding="utf-8", newline="\n").write(
    PAGE.replace("__TOC__", "\n".join(toc)).replace("__BODY__", "\n".join(body)))
print("saved", OUT, "| blocks:", len(BLOCKS), "| bytes:", len(open(OUT, encoding='utf-8').read()))
