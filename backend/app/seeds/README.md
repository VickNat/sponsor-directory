# Seed lists

Canonical companies are seeded from these files. `uv run python -m app.cli seed` loads them, and
re-running it is safe.

| File | What | Source / licence |
|---|---|---|
| `sp500.csv` | S&P 500 constituents: name, ticker, GICS sector/sub-industry, HQ, CIK | [datasets/s-and-p-500-companies](https://github.com/datasets/s-and-p-500-companies), snapshot of 2026-11-05, PDDL-1.0 (public domain). Upstream it is compiled from Wikipedia. |
| `tech_companies.csv` | Hand-curated major tech employers, including private and non-US companies relevant to UK/NL/DK sponsorship | Maintained in this repo. Columns: `name`, `hq_country` (ISO alpha-2), `aliases` (`;`-separated alternative/legal names). |
| `aliases.csv` | Extra names for a seed company from either list, matched on its name: S&P names often differ from the names a company files under (Dow Inc. files as "The Dow Chemical Company") | Maintained in this repo. Columns: `name`, `aliases` (`;`-separated), `note` (why). |

We use the S&P 500 as an open stand-in for the Fortune 500, whose list is Fortune's copyrighted
ranking. Membership is stored as a list tag (`sp500`, `tech`), so a Fortune 500 file can be added
later as another tag without any schema change.

`is_tech` is true for every `tech_companies.csv` entry, and for S&P 500 companies in the GICS
"Information Technology" sector or in the "Interactive Media & Services" or "Interactive Home
Entertainment" sub-industries.

Aliases should be names the company itself operates or files under, e.g. Alphabet ↔ Google or
Meta ↔ Facebook. They should not be separate subsidiary brands that job seekers search for on
their own, e.g. LinkedIn or GitHub.
