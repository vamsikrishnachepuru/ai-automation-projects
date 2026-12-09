# ICP & Intent Scoring

Ranks a list of target accounts by how well they fit the ideal customer profile (ICP) and how strong their buying signals are. Every score shows the evidence behind it, so a rep can see why an account is Tier 1 before reaching out.

> **About this repo:** This is a public, clean-room rebuild of account-scoring pipelines I built at work, where they rank 1,600+ target accounts for outbound. Adding job-change and champion signals there raised scoring accuracy from 80% to 90% (checked with our sales experts). The production version is internal to my company, so this repo uses made-up companies and contains no company code or data.

## The problem

Sales had a long list of accounts and no consistent way to decide who to call first. Fit (are they the right kind of company?) and timing (are they buying now?) were judged by gut feel.

## How it works

**1. ICP fit score (0–100):** cloud provider, target industry, company size and B2B model, each with points set in `config/scoring_config.json`.

**2. Intent score (0–100):** buying signals:

| Signal | Points |
|---|---|
| Cloud migration in the news | 25 |
| Champion job change (a past champion joined the account) | 25 |
| Hiring for FinOps / cloud cost roles | 20 |
| Funding in the last 12 months | 15 |
| Website visits in the last 30 days | 1 each, up to 15 |

**3. Tier:**

- **Tier 1:** ICP 70+ and intent 50+. Reach out now.
- **Tier 2:** ICP 50+ and intent 25+. Nurture.
- **Tier 3:** everything else.

All weights and thresholds live in the config file, so sales leaders can tune them without touching code.

## Run it

Needs Python 3.10+. No third-party packages.

```bash
python scorer.py
```

```
 #  Company                  Tier     ICP Intent
 1  Contoso Ltd              Tier 1   100     79
 2  Adventure Works          Tier 1    90     52
 3  Woodgrove Bank           Tier 1    80     60
 4  Litware                  Tier 1    80     51
 5  Fabrikam Inc             Tier 2   100     39
 ...
Scored 12 accounts. Full results with evidence: output/scored_accounts.csv
```

Each row in the output CSV includes its evidence, for example:

```
Contoso Ltd, Tier 1, 100, 79,
"Cloud: Azure (+35) | Target industry: Software (+25) | 1,200 employees (+25) | B2B (+15) |
 Cloud migration in the news (+25) | Hiring for FinOps / cloud cost roles (+20) |
 A past champion joined this company (+25) | 9 website visits in 30 days (+9)"
```

A full example is in `examples/scored_accounts.csv`.

### Input format

`sample_data/companies.csv` columns: `company, domain, industry, employees, business_model, cloud_provider, signal_cloud_migration, signal_finops_hiring, signal_recent_funding, signal_champion_job_change, website_visits_30d` (signals are 1/0).

In production, the signal columns were filled by AI enrichment (web research and classification) before scoring.

## Tests

```bash
pip install pytest
python -m pytest -q
```

## Tech

Python standard library, config-driven scoring, CSV in and out.
