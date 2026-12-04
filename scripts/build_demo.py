"""Build docs/index.html from runs/map.json.

    python scripts/build_demo.py

Report-style page: a capability switch on top, a board of lender tiles, the fit grid (the page's one chart),
and each lender's detail with the filing quote behind every call. Every number comes from runs/map.json.
"""

from __future__ import annotations

import html
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
REPO = "lender-expansion-map"
CAPS = yaml.safe_load((ROOT / "capabilities.yml").read_text())["capabilities"]
SHORT = {"connect": "Connect and prefill", "signals": "Portfolio signals", "payoff": "Direct payoff",
         "line": "Line increase", "wallet": "Card wallet"}
FITW = {"strong": 2, "some": 1, "none": 0}


def e(s) -> str:
    s = str(s)
    s = s.replace("—", ", ").replace("–", "-")  # house rule: no em or en dashes in visible text
    return html.escape(s)


def fit_of(l, cid):
    if not l.get("map"):
        return "none"
    return next((f["fit"] for f in l["map"]["fits"] if f["capability_id"] == cid), "none")


def tile(l) -> str:
    t = l["ticker"]
    if not l.get("map"):
        return f'<button class="tile" data-t="{t}" data-fits="" type="button"><b>{e(l["name"])}</b><span class="n">{t}</span><span class="tnote">No answer: {e(l.get("error", ""))}</span></button>'
    m = l["map"]
    fits = " ".join(f'{c["id"]}:{fit_of(l, c["id"])}' for c in CAPS)
    top = m["top_initiative"]
    strong = sum(fit_of(l, c["id"]) == "strong" for c in CAPS)
    return (f'<button class="tile" data-t="{t}" data-fits="{fits}" type="button" aria-label="{e(l["name"])}: open detail">'
            f'<span class="thead"><b>{e(l["name"])}</b><span class="n">{t}</span></span>'
            f'<span class="tfit" aria-hidden="true"></span>'
            f'<span class="ttop"><span class="n">First idea</span> {e(SHORT[top["capability_id"]])}</span>'
            f'<span class="tnote">{e(top["initiative"])}</span>'
            f'<span class="tcount"><b>{strong}</b> strong fit{"s" if strong != 1 else ""} of 5</span></button>')


def grid(lenders) -> str:
    """Signature visual: lenders by capabilities, one square per pair, filled by fit."""
    cw, rh, lw, top = 92, 34, 210, 58
    w, h = lw + cw * len(CAPS), top + rh * len(lenders) + 6
    out = [f'<svg class="grid" viewBox="0 0 {w} {h}" role="img" aria-label="Fit of each capability for each lender">',
           '<defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
           '<rect width="6" height="6" fill="var(--paper)"/><line x1="0" y1="0" x2="0" y2="6" stroke="var(--green)" stroke-width="2.4"/></pattern></defs>']
    for j, c in enumerate(CAPS):
        x = lw + cw * j + cw / 2
        for k, word in enumerate(SHORT[c["id"]].split(" ", 1)):
            out.append(f'<text x="{x}" y="{22 + 15 * k}" class="gl" text-anchor="middle">{e(word)}</text>')
    for i, l in enumerate(lenders):
        y = top + rh * i
        out.append(f'<text x="0" y="{y + 21}" class="gn" data-t="{l["ticker"]}">{e(l["name"])}</text>')
        for j, c in enumerate(CAPS):
            f = fit_of(l, c["id"])
            x = lw + cw * j + cw / 2 - 12
            cls = {"strong": "gs", "some": "gm", "none": "g0"}[f]
            out.append(f'<rect x="{x}" y="{y + 5}" width="24" height="24" rx="5" class="{cls}" data-t="{l["ticker"]}" data-c="{c["id"]}">'
                       f'<title>{e(l["name"])}, {e(SHORT[c["id"]])}: {f}</title></rect>')
    out.append("</svg>")
    return "".join(out)


def quote(text, pid, l) -> str:
    form = "10-K" if pid.startswith("K") else "10-Q"
    url = next((f["url"] for f in l["filings"] if f["form"] == form), "#")
    return f'<blockquote>{e(text)} <a class="src n" href="{e(url)}">{form} {e(pid)}</a></blockquote>'


def detail(l) -> str:
    t = l["ticker"]
    if not l.get("map"):
        return f'<section class="lender" id="d-{t}" hidden><h3>{e(l["name"])}</h3><p>No answer for this lender: {e(l.get("error", ""))}.</p></section>'
    m = l["map"]
    top = m["top_initiative"]
    filings = ", ".join(f'<a href="{e(f["url"])}">{f["form"]} for {f["period"]}</a> ({f["paragraphs_kept"]} of {f["paragraphs_in_filing"]} paragraphs read)' for f in l["filings"])
    pr = "".join(f'<li><b>{e(p["priority"])}</b>{quote(p["quote"], p["para_id"], l)}</li>' for p in m["priorities"]) or "<li>None passed the quote check.</li>"
    figs = "".join(f'<tr><td>{e(f["label"])}</td><td class="v">{e(f["value"])}</td><td class="n">{e(f["period"])}</td><td>{quote(f["quote"], f["para_id"], l)}</td></tr>' for f in m["figures"])
    fits = "".join(
        f'<tr data-c="{f["capability_id"]}"><td>{e(SHORT[f["capability_id"]])}</td><td><span class="fit f-{f["fit"]}">{f["fit"]}</span></td>'
        f'<td>{e(f["why"])}<div class="ch">Ask first: {e(f["first_question"]) or "n/a"}</div></td>'
        f'<td class="n">{" ".join(e(x) for x in f["evidence"]) or "none"}</td></tr>' for f in sorted(m["fits"], key=lambda f: -FITW[f["fit"]]))
    drop = "".join(f'<li>{e(d["kind"])}: {e(d["item"])} ({e(d["why"])})</li>' for d in l.get("dropped", []))
    drop_html = (f'<details><summary>{len(l["dropped"])} item{"s" if len(l["dropped"]) != 1 else ""} removed by the quote check</summary><ul>{drop}</ul></details>'
                 if l.get("dropped") else '<p class="ch">Quote check: every quote and figure matched its filing paragraph.</p>')
    return f'''<section class="lender" id="d-{t}" hidden>
<div class="dhead"><h3>{e(l["name"])} <span class="n">{t}</span></h3><p class="ch">{filings}. Cost {l["cost_usd"]:.2f} USD.</p></div>
<p class="point">{e(m["business"])}</p>
<div class="first"><h4>First idea to bring: {e(SHORT[top["capability_id"]])}</h4><p><b>{e(top["initiative"])}</b></p>
<p>{e(top["why_now"])}</p><p><span class="n">Test first</span> {e(top["what_to_test_first"])}</p></div>
<h4>Account brief</h4><p class="brief">{e(m["brief"])}</p>
<h4>What the lender told investors</h4><ul class="pri">{pr}</ul>
<h4>Figures it reported</h4><div class="scroll"><table class="t"><thead><tr><th>Figure</th><th>Value</th><th>Period</th><th>Source</th></tr></thead><tbody>{figs}</tbody></table></div>
<h4>Fit, capability by capability</h4><div class="scroll"><table class="t fits"><thead><tr><th>Capability</th><th>Fit</th><th>Why</th><th>Paragraphs</th></tr></thead><tbody>{fits}</tbody></table></div>
<h4>Already in place</h4><p>{e(m["already_in_place"]) or "Nothing stated in the excerpts."}</p>
{drop_html}
</section>'''


def page(data) -> str:
    L = data["lenders"]
    ok = [l for l in L if l.get("map")]
    strong = {c["id"]: sum(fit_of(l, c["id"]) == "strong" for l in ok) for c in CAPS}
    some = {c["id"]: sum(fit_of(l, c["id"]) == "some" for l in ok) for c in CAPS}
    paras = sum(f["paragraphs_kept"] for l in L for f in l["filings"])
    allp = sum(f["paragraphs_in_filing"] for l in L for f in l["filings"])
    quotes = sum(len(l["map"]["priorities"]) + len(l["map"]["figures"]) for l in ok)
    dropped = sum(len(l.get("dropped", [])) for l in ok)
    best = max(CAPS, key=lambda c: (strong[c["id"]], some[c["id"]]))
    seg = '<button type="button" role="radio" aria-checked="true" data-c="all">All five</button>' + "".join(
        f'<button type="button" role="radio" aria-checked="false" data-c="{c["id"]}">{e(SHORT[c["id"]])}&nbsp; <span>{strong[c["id"]]}</span></button>' for c in CAPS)
    caps_html = "".join(f'<li><b>{e(c["name"])}.</b> {e(c["does"])}</li>' for c in CAPS)
    css = (ROOT / "scripts" / "page.css").read_text()
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Lender expansion map</title>
<meta name="description" content="{len(ok)} public lenders' latest 10-K and 10-Q filings, read and mapped to five liability-data and payoff capabilities; {e(SHORT[best["id"]]).lower()} fits {strong[best["id"]]} of them strongly.">
<style>{css}</style></head><body><main>
<div class="head"><h1>Lender expansion map</h1>
<p class="lead">Reads each public consumer lender's latest 10-K and 10-Q, then shows where five liability-data and payoff capabilities fit what the lender itself told investors, with the filing quote behind every call.</p></div>

<section class="verdict" aria-labelledby="board-h">
 <div class="vhead"><h2 id="board-h">{len(ok)} lenders, five capabilities</h2><p>Strong fits shown per capability. <b>{quotes} quotes</b> checked word for word against the filings.</p></div>
 <div class="bar"><div class="seg" role="radiogroup" aria-label="Show fit for one capability">{seg}</div></div>
 <div class="board">{"".join(tile(l) for l in L)}</div>
 <div class="legend"><span><i class="ks"></i>Strong fit</span><span><i class="km"></i>Some fit</span><span><i class="k0"></i>No evidence in the filing</span><span>Select a lender to read its map.</span></div>
</section>

<div class="layout"><div class="content">
<h2 id="grid">The fit grid</h2>
<p class="point">One square per lender and capability. A square is filled only when the lender's own filing names a goal, product or problem that the capability serves; the quote is in the lender's detail below.</p>
<div class="gridwrap">{grid(L)}</div>

<h2 id="detail">Lender detail</h2>
<p class="note" id="pick">Select a lender on the board or in the grid.</p>
{"".join(detail(l) for l in L)}

<h2 id="how">How it works</h2>
<ol class="steps">
<li><b>Fetch.</b> Pulls each lender's newest 10-K and the 10-Q filed after it from SEC EDGAR.</li>
<li><b>Cut by code.</b> Keeps the Business and MD&amp;A sections and the paragraphs about lending, borrowers and growth: {paras:,} of {allp:,} paragraphs, so the model reads a few percent of each filing.</li>
<li><b>Map.</b> Claude Opus 5.5 reads each lender's excerpts once, in one Message Batch, and returns priorities, reported figures, a fit for each capability, a first idea and a short brief, as JSON.</li>
<li><b>Check by code.</b> Every quote must appear word for word in the paragraph it cites, and every figure's number must sit inside its quote. {dropped} item{"s" if dropped != 1 else ""} failed and {"were" if dropped != 1 else "was"} removed.</li>
</ol>
<h3>The five capabilities</h3><ul class="caps">{caps_html}</ul>
</div>

<aside class="side" aria-label="About this build">
 <nav aria-label="On this page"><a href="#board-h">Board</a><a href="#grid">The fit grid</a><a href="#detail">Lender detail</a><a href="#how">How it works</a></nav>
 <div><h3>Data</h3><p>Lender text and figures: each lender's own 10-K and 10-Q on SEC EDGAR, linked in its detail. Capability list: Method's public Fall 2026 release notes for lenders and commerce. Nothing is synthetic. Fit calls, first ideas and briefs are model output, checked against the filings by code.</p></div>
 <div><h3>Cost</h3><p>{len(ok)} lenders in one batch on Claude Opus 5.5: <b>{data["total_cost_usd"]:.2f} USD</b> in total. Run {e(data["generated"])}.</p></div>
 <div><h3>Run it yourself</h3><p>Python 3.12. SEC asks for a name and email.</p><pre>SEC_USER_AGENT="you you@x.com" \\
  python scripts/fetch_filings.py
ANTHROPIC_API_KEY=... \\
  python scripts/run_map.py
python scripts/build_demo.py</pre></div>
 <div><a class="pill" href="https://github.com/pg2342-hub/{REPO}">Code on GitHub</a></div>
</aside></div>
</main>
<script>{(ROOT / "scripts" / "page.js").read_text()}</script></body></html>'''


def main() -> int:
    data = json.loads((ROOT / "runs" / "map.json").read_text())
    out = page(data)
    assert not re.search("[–—]", re.sub(r"<[^>]+>", "", out)), "dash in visible text"
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(out, encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_chrome.py"), str(ROOT / "docs" / "index.html"), "--repo", REPO], check=True)
    print("docs/index.html written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
