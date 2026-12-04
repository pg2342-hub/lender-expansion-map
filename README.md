# Lender expansion map

Reads each public consumer lender's latest 10-K and 10-Q from SEC EDGAR and maps where five liability-data and payoff capabilities fit what the lender itself told investors. Every priority and figure on the map carries the filing quote behind it, and code checks each quote word for word before it reaches the page.

Demo: https://pranavgudise.dev/lender-expansion-map/

## What it does

1. **Fetch** (`scripts/fetch_filings.py`): newest 10-K per lender, and the 10-Q filed after it.
2. **Cut by code** (`mapper/excerpt.py`): keeps Business and MD&A paragraphs about lending, borrowers and growth, so the model reads about 15,000 tokens per filing, not 150,000.
3. **Map** (`scripts/run_map.py`): one Message Batch on Claude Opus 5.5, structured JSON out: priorities, reported figures, a fit per capability, where it fits first, and a short summary, written about the lender in the third person.
4. **Check by code** (`mapper/check.py`): drops any quote not found word for word in its cited paragraph, any figure whose number and unit are not in its own quote, and any sentence with a number not found in the lender's checked quotes or cited paragraphs or written as a sales pitch. Each removal is listed on the page.
5. **Page** (`scripts/build_demo.py`): builds `docs/index.html` from `runs/map.json`.

The five capabilities (`capabilities.yml`) are taken from one vendor's public Fall 2026 release notes for lenders and commerce. Lenders are in `lenders.yml`.

## Run it

```
pip install -r requirements.txt
SEC_USER_AGENT="Your Name you@example.com" python scripts/fetch_filings.py
ANTHROPIC_API_KEY=... python scripts/run_map.py      # or --only SOFI,LC
python scripts/build_demo.py
pytest -q
```

`python scripts/run_map.py --assemble` re-checks the saved answers in `runs/raw/` and rebuilds the map with no API key. The `map` workflow runs all of it in GitHub Actions.
