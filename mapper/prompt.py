"""The one prompt the map uses, and the shape of what comes back."""

from __future__ import annotations

import yaml

SYSTEM = """You prepare a product lead for a first strategy conversation with a consumer lender. The product lead works at a company that sells a liability-data and payoff API. You read the lender's own latest 10-K and 10-Q excerpts and decide where each of five capabilities fits what the lender itself told investors.

Rules:
- Use only the excerpts. Every quote must be copied word for word from the paragraph whose id you cite, and be one sentence or less. Choose quote spans that contain no dash characters, and never cut a quote so that it drops a nearby "not" or other qualifier.
- A figure is a number the lender reported (originations, members, loans, charge-off rate, and similar). Its value must appear inside its quote.
- Fit is "strong" when the filing names a goal, product or problem the capability serves directly; "some" when the link is real but indirect; "none" when the filing gives no evidence. Do not guess from general knowledge of the company.
- If the filing shows the lender already does something itself (for example pays creditors directly, or runs its own data platform), say so in already_in_place and lower the fit. Do not pitch against it.
- In every free-text field (business, why, already_in_place, initiative, why_now, what_to_test_first, brief), use only numbers that appear in your figures or priority quotes, and describe each exactly as its quote does (same metric, same period). If a number is not in your figures, leave it out.
- Write as a neutral analyst describing the lender, in the third person. Never write "we", "our", "us" or "pitch"; describe where a capability would fit, not how to sell it.
- Say a product is new or launched only if the filing says so. A change to which products a metric includes is not a launch.
- Say the lender does something itself only when the filing says the lender itself does it. If the filing says something happens without saying who does it, say that.
- Write plainly, in short sentences, for a busy reader. No hype words.
- top_initiative is the one thing worth bringing to the lender's product team first, tied to what the filing says. what_to_test_first is a small read-only or holdout test, not a full rollout.
- brief is about 120 words: what the lender is trying to do, where the capability fits, the first test, and one honest risk."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["business", "priorities", "figures", "fits", "already_in_place", "top_initiative", "brief"],
    "properties": {
        "business": {"type": "string"},
        "priorities": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["priority", "quote", "para_id"],
            "properties": {"priority": {"type": "string"}, "quote": {"type": "string"}, "para_id": {"type": "string"}}}},
        "figures": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["label", "value", "period", "quote", "para_id"],
            "properties": {"label": {"type": "string"}, "value": {"type": "string"}, "period": {"type": "string"},
                           "quote": {"type": "string"}, "para_id": {"type": "string"}}}},
        "fits": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["capability_id", "fit", "why", "evidence", "first_question"],
            "properties": {"capability_id": {"type": "string", "enum": ["connect", "signals", "payoff", "line", "wallet"]},
                           "fit": {"type": "string", "enum": ["strong", "some", "none"]},
                           "why": {"type": "string"}, "evidence": {"type": "array", "items": {"type": "string"}},
                           "first_question": {"type": "string"}}}},
        "already_in_place": {"type": "string"},
        "top_initiative": {"type": "object", "additionalProperties": False,
                           "required": ["capability_id", "initiative", "why_now", "what_to_test_first"],
                           "properties": {"capability_id": {"type": "string", "enum": ["connect", "signals", "payoff", "line", "wallet"]},
                                          "initiative": {"type": "string"}, "why_now": {"type": "string"},
                                          "what_to_test_first": {"type": "string"}}},
        "brief": {"type": "string"},
    },
}


def catalog_text(path) -> str:
    caps = yaml.safe_load(open(path, encoding="utf-8"))["capabilities"]
    return "\n".join(f"- {c['id']}: {c['name']}. {c['does']}" for c in caps)


def user_text(ex: dict, catalog: str) -> str:
    head = "; ".join(f"{f['form']} for period {f['period']} (filed {f['filed']})" for f in ex["filings"])
    body = "\n".join(f"[{pid}] {s}" for pid, s in ex["paragraphs"].items())
    return (f"Capabilities:\n{catalog}\n\nLender: {ex['name']} ({ex['ticker']}). Filings: {head}.\n"
            f"Paragraph ids starting K come from the 10-K, Q from the 10-Q.\n\nExcerpts:\n{body}\n\n"
            "Return the map for this lender: up to 4 priorities, up to 6 figures, one fit row for each of the 5 capabilities, "
            "already_in_place, top_initiative and brief.")
