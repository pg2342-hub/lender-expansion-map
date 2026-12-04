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


DASH = re.compile("[\u2013\u2014]")


def quote_ok(quote: str, para: str | None) -> bool:
    """Word for word in the paragraph, at least 20 characters, and no dash (the page shows quotes exactly as filed)."""
    if not para or len(quote.strip()) < 20 or DASH.search(quote):
        return False
    q = norm(quote).strip(" .\"'")
    return q in norm(para)


UNIT = r"(%|percent|bps|basis points|thousand|million|billion|trillion)"
VAL = re.compile(r"\$?(\d[\d,]*(?:\.\d+)?)\s*" + UNIT + "?", re.I)


def _found(num: str, unit: str | None, src: str) -> bool:
    """The number appears as a whole token in src, followed by the same unit when one is given."""
    pat = r"(?<![\d.,])" + re.escape(num) + r"(?!\d|[.,]\d)"
    if unit:
        u = unit.lower()
        u = r"(%|percent)" if u in ("%", "percent") else re.escape(u)
        pat += r"\s*" + u
    return re.search(pat, src, re.I) is not None


def number_in(value: str, quote: str) -> bool:
    toks = VAL.findall(value)
    return bool(toks) and all(_found(n.rstrip("."), u or None, quote) for n, u in toks)


NUM = re.compile(r"\$?\d[\d,]*(?:\.\d+)?(?:\s*" + UNIT + ")?", re.I)


def unsupported_numbers(text: str, src: str) -> list[str]:
    out = []
    text = re.sub(r"\b[KQ]-\d{3}\b|\b10-[KQ]\b", " ", text)  # paragraph ids and form names are not numbers
    for m in NUM.finditer(text):
        tok = m.group(0)
        num = re.match(r"\$?(\d[\d,]*(?:\.\d+)?)", tok).group(1).rstrip(".,")
        unit = m.group(1)
        if re.fullmatch(r"(19|20)\d\d", num) and not unit:
            continue  # years are fine
        if len(re.sub(r"\D", "", num)) < 2 and not unit:
            continue  # bare single digits (counts like "five" written as 5) are fine
        if not _found(num, unit, src):
            out.append(tok.strip().rstrip(".,"))
    return out


VOICE = re.compile(r"\b([Ww]e|[Oo]urs?|us|[Pp]itch\w*)\b")


def _sentences(t: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?])\s+(?=[A-Z\"(])", t.strip()) if x]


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

    # Free text: a sentence with a number that is not in this lender's checked quotes or the paragraphs its fits cite,
    # or written in a seller's voice (we, our, pitch), is removed from the page and counted.
    cited = {i for f in fits for i in f.get("evidence", [])}
    src = " ".join([f["quote"] for f in figs] + [p["quote"] for p in pr] + [paras[i] for i in cited if i in paras])

    def scrub(field: str, txt: str) -> str:
        keep = []
        for sent in _sentences(txt or ""):
            bad = unsupported_numbers(sent, src)
            if bad:
                dropped.append({"kind": "number", "item": f"{field}: {', '.join(bad)}", "why": "sentence removed: number not in this lender's checked quotes"})
            elif VOICE.search(sent):
                dropped.append({"kind": "voice", "item": f"{field}: {VOICE.search(sent).group(0)}", "why": "sentence removed: written as a seller, not about the lender"})
            else:
                keep.append(sent)
        return " ".join(keep)

    for k in ("business", "already_in_place", "brief"):
        clean[k] = scrub(k, result.get(k, ""))
    top0 = result.get("top_initiative") or {}
    clean["top_initiative"] = {**top0, **{k: scrub(f"top_initiative.{k}", top0.get(k, "")) for k in ("initiative", "why_now", "what_to_test_first")}}
    clean["fits"] = fits = [{**f, "why": scrub(f"fit.{f['capability_id']}", f.get("why", "")),
                             "first_question": scrub(f"question.{f['capability_id']}", f.get("first_question", ""))} for f in fits]

    top = result.get("top_initiative") or {}
    if top.get("capability_id") not in CAPS:
        dropped.append({"kind": "initiative", "item": str(top.get("capability_id")), "why": "unknown capability"})
    return clean, dropped
