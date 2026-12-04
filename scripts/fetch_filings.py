"""Pull each lender's latest 10-K and latest 10-Q from SEC EDGAR and keep the paragraphs worth reading.

    SEC_USER_AGENT="Name email" python scripts/fetch_filings.py

Writes data/filings/<TICKER>/excerpt.json: the filing URLs and dates, and numbered paragraphs (K-001..., Q-001...)
picked by mapper/excerpt.py. SEC asks automated clients to identify themselves with a name and contact email.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mapper.excerpt import html_to_paragraphs, select  # noqa: E402

UA = os.environ.get("SEC_USER_AGENT", "lender-expansion-map github.com/pg2342-hub/lender-expansion-map")


def get(url: str) -> bytes:
    err = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception as exc:  # SEC allows 10 requests a second; back off and retry
            err = exc
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"{url}: {err}")


def latest(cik: int) -> dict[str, dict]:
    """Newest 10-K, and the newest 10-Q filed after it (if any)."""
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    r = sub["filings"]["recent"]
    rows = [{"form": r["form"][i], "filed": r["filingDate"][i], "period": r["reportDate"][i],
             "acc": r["accessionNumber"][i], "doc": r["primaryDocument"][i]} for i in range(len(r["form"]))]
    out = {}
    k = next((x for x in rows if x["form"] == "10-K"), None)
    if k:
        out["10-K"] = k
        q = next((x for x in rows if x["form"] == "10-Q" and x["filed"] > k["filed"]), None)
        if q:
            out["10-Q"] = q
    return out


def main() -> int:
    lenders = yaml.safe_load((ROOT / "lenders.yml").read_text())["lenders"]
    tickers = json.loads(get("https://www.sec.gov/files/company_tickers.json"))
    cik_of = {v["ticker"].upper(): int(v["cik_str"]) for v in tickers.values()}
    missing = []
    for l in lenders:
        t = l["ticker"]
        cik = l.get("cik") or cik_of.get(t)
        if not cik:
            missing.append(t)
            print(t, "not in SEC ticker list; skipped")
            continue
        filings = latest(cik)
        paras, meta = {}, []
        for form, f in filings.items():
            url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{f['acc'].replace('-', '')}/{f['doc']}"
            html = get(url).decode("utf-8", errors="replace")
            time.sleep(0.2)
            all_paras = html_to_paragraphs(html)
            kept = select(all_paras, form)
            prefix = "K" if form == "10-K" else "Q"
            for i, s in enumerate(kept, 1):
                paras[f"{prefix}-{i:03d}"] = s
            meta.append({"form": form, "filed": f["filed"], "period": f["period"], "url": url,
                         "paragraphs_in_filing": len(all_paras), "paragraphs_kept": len(kept),
                         "chars_kept": sum(len(s) for s in kept)})
            print(t, form, f["period"], f"{len(kept)}/{len(all_paras)} paragraphs kept")
        folder = ROOT / "data" / "filings" / t
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "excerpt.json").write_text(json.dumps(
            {"ticker": t, "name": l["name"], "cik": cik, "filings": meta, "paragraphs": paras}, indent=1), encoding="utf-8")
    if missing:
        (ROOT / "data" / "filings" / "missing.json").write_text(json.dumps(missing), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
