"""Map every lender in one Message Batch (half price), check the answers in code, and save the map.

    ANTHROPIC_API_KEY=... python scripts/run_map.py [--only SOFI,LC]

Reads data/filings/<T>/excerpt.json. Writes runs/raw/<T>.json (the model's answer and usage), runs/map.json
(checked answers, what the checks dropped, and cost).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import anthropic  # noqa: E402
from anthropic.types.message_create_params import MessageCreateParamsNonStreaming  # noqa: E402
from anthropic.types.messages.batch_create_params import Request  # noqa: E402

from mapper.check import check  # noqa: E402
from mapper.prompt import SCHEMA, SYSTEM, catalog_text, user_text  # noqa: E402

MODEL = "claude-opus-5-5"
# Batch prices, USD per million tokens (half of standard): input, output, cache read, cache write.
PRICE = {"in": 2.0, "out": 10.0, "cache_read": 0.10, "cache_write": 2.5}


def cost(u: dict) -> float:
    return round((u["input_tokens"] * PRICE["in"] + u["output_tokens"] * PRICE["out"]
                  + u.get("cache_read_input_tokens", 0) * PRICE["cache_read"]
                  + u.get("cache_creation_input_tokens", 0) * PRICE["cache_write"]) / 1e6, 4)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = {t.strip().upper() for t in args.only.split(",") if t.strip()}
    catalog = catalog_text(ROOT / "capabilities.yml")
    exs = {}
    for p in sorted((ROOT / "data" / "filings").glob("*/excerpt.json")):
        ex = json.loads(p.read_text())
        if not only or ex["ticker"] in only:
            exs[ex["ticker"]] = ex
    raw_dir = ROOT / "runs" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    client = anthropic.Anthropic(max_retries=4)
    system = [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}]
    reqs = [Request(custom_id=t, params=MessageCreateParamsNonStreaming(
        model=MODEL, max_tokens=16000, system=system,
        thinking={"type": "adaptive"}, output_config={"effort": "high", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": user_text(ex, catalog)}])) for t, ex in exs.items()]
    batch = client.messages.batches.create(requests=reqs)
    print("batch", batch.id, len(reqs), "requests")
    start = time.time()
    while True:
        b = client.messages.batches.retrieve(batch.id)
        if b.processing_status == "ended":
            break
        if time.time() - start > 80 * 60:
            print("batch still running after 80 minutes; rerun to collect", batch.id)
            return 1
        time.sleep(30)

    for res in client.messages.batches.results(batch.id):
        t = res.custom_id
        if res.result.type != "succeeded":
            (raw_dir / f"{t}.json").write_text(json.dumps({"ticker": t, "error": res.result.type}), encoding="utf-8")
            print(t, res.result.type)
            continue
        msg = res.result.message
        u = msg.usage.model_dump()
        text = next((blk.text for blk in msg.content if blk.type == "text"), "")
        rec = {"ticker": t, "batch": batch.id, "run_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), "model": msg.model, "stop_reason": msg.stop_reason,
               "usage": {k: u.get(k) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")},
               "answer": json.loads(text) if msg.stop_reason == "end_turn" and text else None}
        rec["cost_usd"] = cost(rec["usage"])
        (raw_dir / f"{t}.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
        print(t, msg.stop_reason, rec["cost_usd"])

    assemble()
    return 0


def assemble() -> None:
    """Check every saved answer against its excerpts and write runs/map.json. Needs no API key."""
    raws = [json.loads(p.read_text()) for p in sorted((ROOT / "runs" / "raw").glob("*.json"))]
    run = max((r.get("run_date", "") for r in raws), default="") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out = {"generated": run, "model": MODEL, "lenders": [], "total_cost_usd": 0.0}
    for rec in raws:
        ex = json.loads((ROOT / "data" / "filings" / rec["ticker"] / "excerpt.json").read_text())
        row = {"ticker": ex["ticker"], "name": ex["name"], "filings": ex["filings"], "cost_usd": rec.get("cost_usd", 0),
               "usage": rec.get("usage", {})}
        if rec.get("answer"):
            clean, dropped = check(rec["answer"], ex["paragraphs"])
            row.update(map=clean, dropped=dropped,
                       paragraphs={pid: ex["paragraphs"][pid] for pid in _cited(clean) if pid in ex["paragraphs"]})
        else:
            row.update(map=None, dropped=[], error=rec.get("error") or rec.get("stop_reason"))
        out["total_cost_usd"] = round(out["total_cost_usd"] + row["cost_usd"], 4)
        out["lenders"].append(row)
    (ROOT / "runs" / "map.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("map.json:", len(out["lenders"]), "lenders, $", out["total_cost_usd"])


def _cited(m: dict) -> set[str]:
    ids = {p["para_id"] for p in m["priorities"]} | {f["para_id"] for f in m["figures"]}
    for f in m["fits"]:
        ids |= set(f.get("evidence", []))
    return ids


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--assemble":
        assemble()
        sys.exit(0)
    sys.exit(main())
