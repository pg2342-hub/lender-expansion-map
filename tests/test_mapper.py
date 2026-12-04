from mapper.check import check, number_in, quote_ok
from mapper.excerpt import html_to_paragraphs, select, tag_sections

FILLER = "We provide personal loans to members and refinance credit card debt for borrowers who apply online. " * 4

HTML = f"""<html><body>
<p>Item 1. Business</p><p>{FILLER}</p>
<p>Item 1A. Risk Factors</p><p>Borrowers may default on personal loans and credit card debt could rise sharply. {FILLER}</p>
<p>Item 7. Management's Discussion and Analysis</p>
<p>Personal loan originations were $4.9 billion in the quarter, and members grew to 11.7 million as debt consolidation demand rose. {FILLER}</p>
<p>The weather was nice and nothing about lending appears in this sentence at all, which is long enough to count as prose for sure yes.</p>
</body></html>"""


def test_paragraphs_and_sections():
    paras = html_to_paragraphs(HTML)
    secs = dict((s, sec) for sec, s in tag_sections(paras))
    assert any(sec == "7" for sec in secs.values())
    assert any(sec == "1A" for sec in secs.values())


def test_select_skips_risk_factors_and_off_topic():
    kept = select(html_to_paragraphs(HTML), "10-K", budget_chars=100000)
    assert any("originations were $4.9 billion" in s for s in kept)
    assert not any("may default" in s for s in kept)
    assert not any("weather" in s for s in kept)


def test_quote_and_number_checks():
    para = "Personal loan originations were $4.9 billion in the quarter, and members grew to 11.7 million."
    assert quote_ok("originations were $4.9 billion in the quarter", para)
    assert not quote_ok("originations were $5.9 billion in the quarter", para)
    assert number_in("$4.9 billion", "originations were $4.9 billion")
    assert not number_in("$4.8 billion", "originations were $4.9 billion")


def test_check_drops_bad_items_and_fills_missing_fits():
    paras = {"K-001": "Personal loan originations were $4.9 billion in the quarter."}
    ans = {
        "priorities": [{"priority": "grow loans", "quote": "Personal loan originations were $4.9 billion", "para_id": "K-001"},
                       {"priority": "made up", "quote": "We will double members next year", "para_id": "K-001"}],
        "figures": [{"label": "originations", "value": "$4.9 billion", "period": "Q3", "quote": "originations were $4.9 billion", "para_id": "K-001"},
                    {"label": "wrong", "value": "$7 billion", "period": "Q3", "quote": "originations were $4.9 billion", "para_id": "K-001"}],
        "fits": [{"capability_id": "payoff", "fit": "strong", "why": "x", "evidence": ["K-001"], "first_question": "q"},
                 {"capability_id": "signals", "fit": "some", "why": "x", "evidence": ["K-999"], "first_question": "q"}],
        "top_initiative": {"capability_id": "payoff", "initiative": "i", "why_now": "w", "what_to_test_first": "t"},
    }
    clean, dropped = check(ans, paras)
    assert len(clean["priorities"]) == 1 and len(clean["figures"]) == 1
    fits = {f["capability_id"]: f for f in clean["fits"]}
    assert fits["signals"]["fit"] == "none" and set(fits) == {"connect", "signals", "payoff", "line", "wallet"}
    assert len(dropped) == 4


def test_evidence_ids_with_quotes_are_trimmed():
    paras = {"K-001": "Personal loan originations were $4.9 billion in the quarter."}
    ans = {"priorities": [], "figures": [], "top_initiative": {"capability_id": "payoff"},
           "fits": [{"capability_id": "payoff", "fit": "some", "why": "x", "evidence": ["K-001: Personal loan originations"], "first_question": "q"}]}
    clean, dropped = check(ans, paras)
    assert next(f for f in clean["fits"] if f["capability_id"] == "payoff")["evidence"] == ["K-001"] and not dropped


def test_free_text_numbers_must_come_from_quotes():
    from mapper.check import unsupported_numbers
    src = "originations were $4.9 billion and grew 69% in 2026"
    assert unsupported_numbers("Originations of $4.9 billion grew 69% in 2026.", src) == []
    assert unsupported_numbers("Average loan is $3,400 and 12 steps.", src) == ["$3,400", "12"]


def test_numbers_match_whole_tokens_and_units():
    assert not number_in("$4.9 million", "originations were $4.9 billion")
    assert not number_in("5%", "revenue grew 15% this year")
    assert number_in("15%", "revenue grew 15% this year")
    from mapper.check import unsupported_numbers
    assert unsupported_numbers("Loans 60 days past due.", "we have 1,600 members") == ["60"]
    assert unsupported_numbers("Rates rose 9%.", "rates rose 19%") == ["9%"]


def test_quotes_with_dashes_or_too_short_fail():
    para = "Our platform — built in house — serves members across the country every day."
    assert not quote_ok("Our platform — built in house", para)
    assert not quote_ok("built in house", para)
    assert quote_ok("serves members across the country every day", para)


def test_seller_voice_and_unsupported_sentences_are_removed():
    paras = {"K-001": "Personal loan originations were $4.9 billion in the quarter."}
    ans = {"priorities": [], "figures": [], "business": "The lender makes personal loans. Our data would help them.",
           "brief": "Originations were $4.9 billion. Average loan is $3,400.",
           "top_initiative": {"capability_id": "payoff", "initiative": "Pitch payoff data.", "why_now": "", "what_to_test_first": ""},
           "fits": [{"capability_id": "payoff", "fit": "some", "why": "x", "evidence": ["K-001"], "first_question": "q"}]}
    clean, dropped = check(ans, paras)
    assert clean["business"] == "The lender makes personal loans."
    assert clean["brief"] == "Originations were $4.9 billion."
    assert clean["top_initiative"]["initiative"] == ""
    assert sorted(d["kind"] for d in dropped) == ["number", "voice", "voice"]
