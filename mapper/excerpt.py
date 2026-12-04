"""Turn a 10-K or 10-Q into the paragraphs worth reading.

A 10-K runs to 100,000+ words, most of it risk factors and legal notes. Code picks the business and MD&A
sections and the paragraphs in them that talk about lending products, borrowers and growth, so the model
reads about 15,000 tokens per filing instead of 150,000.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser

BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section"}
SKIP = {"script", "style", "head", "title", "ix:header"}

# Words that mark a paragraph as being about the lending business (weight 1 each, counted once per term).
TERMS = [
    "personal loan", "debt consolidation", "consolidat", "credit card", "refinanc", "originat", "member",
    "cross-sell", "cross sell", "delinquen", "charge-off", "conversion", "funnel", "application", "underwrit",
    "payoff", "pay off", "paid directly", "creditor", "home equity", "heloc", "line increase", "credit line",
    "balance transfer", "acquisition cost", "customer acquisition", "retention", "engagement", "product",
    "partner", "loan platform", "repeat", "returning", "existing customers", "existing members", "fraud",
    "identity", "verification", "card", "deposit", "approval", "borrower", "debt", "lending",
]
# Sections a reader of strategy wants. 10-K: Item 1 Business, Item 7 MD&A. 10-Q: Item 2 MD&A.
KEEP = {"10-K": {"1", "7"}, "10-Q": {"2"}}
ITEM = re.compile(r"^\s*item\s+(\d{1,2}[a-c]?)\s*[\.:\-—–]?", re.I)


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_paragraphs(html: str) -> list[str]:
    p = _Text()
    p.feed(html)
    text = "".join(p.out).replace("\xa0", " ")
    paras = []
    for chunk in re.split(r"\n\s*\n|\n", text):
        s = re.sub(r"\s+", " ", chunk).strip()
        if s:
            paras.append(s)
    return paras


def tag_sections(paras: list[str]) -> list[tuple[str, str]]:
    """Label each paragraph with the Item it sits under. Headings are short paragraphs that start with 'Item N'."""
    out, cur = [], ""
    for s in paras:
        m = ITEM.match(s)
        if m and len(s) < 160:
            cur = m.group(1).upper()
        out.append((cur, s))
    return out


def score(s: str) -> int:
    low = s.lower()
    return sum(1 for t in TERMS if t in low)


def is_prose(s: str) -> bool:
    letters = sum(c.isalpha() for c in s)
    return len(s) >= 200 and letters / max(1, len(s)) > 0.6


def select(paras: list[str], form: str, budget_chars: int = 60000) -> list[str]:
    """Keep prose paragraphs from the wanted sections, best-scoring first, in filing order, within the budget."""
    tagged = tag_sections(paras)
    want = KEEP.get(form, set())
    pool = [s for sec, s in tagged if sec in want and is_prose(s)]
    if sum(len(s) for s in pool) < 8000:  # headings not found: fall back to everything except risk factors
        pool = [s for sec, s in tagged if sec != "1A" and is_prose(s)]
    ranked = sorted(range(len(pool)), key=lambda i: (-score(pool[i]), i))
    keep, used = set(), 0
    for i in ranked:
        if score(pool[i]) == 0:
            break
        if used + len(pool[i]) > budget_chars:
            continue
        keep.add(i)
        used += len(pool[i])
    return [pool[i] for i in sorted(keep)]
