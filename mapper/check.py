"""Code checks on the model's map, so nothing reaches the page that the filing does not say.

Every quote must appear word for word in the paragraph it cites, and every figure's number must appear in
its own quote. Anything that fails is dropped and counted, not fixed by hand.
"""

from __future__ import annotations

import re

CAPS = {"connect", "signals", "payoff", "line", "wallet"}


def norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_ok(quote: str, para: str | None) -> bool:
    if not para or len(quote.strip()) < 12:
        return False
    q = norm(quote).strip(" .\"'")
    return q in norm(para)


def number_in(value: str, quote: str) -> bool:
    nums = re.findall(r"\d[\d,]*\.?\d*", value)
    return bool(nums) and all(n.rstrip(".") in quote for n in nums)


NUM = re.compile(r"\$?\d[\d,]*\.?\d*")


def unsupported_numbers(text: str, src: str) -> list[str]:
    out = []
    text = re.sub(r"\b[KQ]-\d{3}\b", " ", text)  # paragraph ids are not numbers
    for n in NUM.findall(text):
        core = n.lstrip("$").rstrip(".,")
        if len(re.sub(r"\D", "", core)) < 2 or re.fullmatch(r"(19|20)\d\d", core):
            continue  # single digits and years are fine
        if core not in src:
            out.append(n.rstrip(".,"))
    return out


def _pid(x: str) -> str:
    m = re.match(r"\s*([KQ]-\d{3})\b", x)
    return m.group(1) if m else x


def check(result: dict, paras: dict[str, str]) -> tuple[dict, list[dict]]:
    """Return the cleaned result and a list of what was dropped and why."""
    dropped: list[dict] = []
    clean = dict(result)

    pr = []
    for p in result.get("priorities", []):
        if quote_ok(p["quote"], paras.get(p["para_id"])):
            pr.append(p)
        else:
            dropped.append({"kind": "priority", "item": p.get("priority", ""), "why": "quote not found in the cited paragraph"})
    clean["priorities"] = pr

    figs = []
    for f in result.get("figures", []):
        if not quote_ok(f["quote"], paras.get(f["para_id"])):
            dropped.append({"kind": "figure", "item": f.get("label", ""), "why": "quote not found in the cited paragraph"})
        elif not number_in(f["value"], f["quote"]):
            dropped.append({"kind": "figure", "item": f.get("label", ""), "why": "number not in its own quote"})
        else:
            figs.append(f)
    clean["figures"] = figs

    fits = []
    seen = set()
    for f in result.get("fits", []):
        cid = f.get("capability_id")
        if cid not in CAPS or cid in seen:
            dropped.append({"kind": "fit", "item": str(cid), "why": "unknown or repeated capability"})
            continue
        seen.add(cid)
        # The model sometimes writes "K-014: <quote>" instead of "K-014"; keep the id it named.
        f = {**f, "evidence": [_pid(x) for x in f.get("evidence", [])]}
        bad = [e for e in f.get("evidence", []) if e not in paras]
        if bad:
            dropped.append({"kind": "fit", "item": cid, "why": f"cites paragraphs that do not exist: {', '.join(bad)}"})
            f = {**f, "evidence": [e for e in f["evidence"] if e in paras]}
        if f["fit"] != "none" and not f["evidence"]:
            dropped.append({"kind": "fit", "item": cid, "why": "fit claimed with no evidence; set to none"})
            f = {**f, "fit": "none"}
        fits.append(f)
    for cid in sorted(CAPS - seen):
        fits.append({"capability_id": cid, "fit": "none", "why": "Not scored.", "evidence": [], "first_question": ""})
    clean["fits"] = fits

    # Numbers in free text must come from this lender's checked quotes or the paragraphs its fits cite.
    cited = {i for f in fits for i in f.get("evidence", [])}
    src = " ".join([f["quote"] for f in figs] + [p["quote"] for p in pr] + [paras[i] for i in cited if i in paras])
    texts = [("business", result.get("business", "")), ("already_in_place", result.get("already_in_place", "")),
             ("brief", result.get("brief", ""))]
    texts += [(f"top_initiative.{k}", (result.get("top_initiative") or {}).get(k, "")) for k in ("initiative", "why_now", "what_to_test_first")]
    texts += [(f"fit.{f['capability_id']}", f.get("why", "")) for f in fits]
    for field, txt in texts:
        for n in unsupported_numbers(txt, src):
            dropped.append({"kind": "number", "item": f"{field}: {n}", "why": "number in free text not found in this lender's checked quotes"})

    top = result.get("top_initiative") or {}
    if top.get("capability_id") not in CAPS:
        dropped.append({"kind": "initiative", "item": str(top.get("capability_id")), "why": "unknown capability"})
    return clean, dropped
