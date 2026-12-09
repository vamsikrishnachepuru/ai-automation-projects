# Deal Nudge Bot

A small bot that finds sales deals stuck too long in a pipeline stage and nudges the right team in Google Chat, so stalled deals get followed up early.

> **About this repo:** This is a public, clean-room rebuild of a tool I built and run at work. The production version is internal to my company, so this repo uses synthetic sample data and contains no company code or data.

## The problem

Deals quietly sit in Discovery or Proposal for weeks. By the time anyone notices in a pipeline review, the buyer has gone cold. Managers were checking stage ages by hand.

## What it does

1. Reads a deals export (CSV) with each deal's current stage and the date it entered that stage.
2. Compares days-in-stage with a time limit for each stage (`config/stage_limits.json`).
3. Flags every deal over its limit, most overdue first.
4. Posts a nudge to that deal's Google Chat space through an incoming webhook, or prints it in dry-run mode.

Example output:

```
Checked 8 deals on 2026-12-09: 4 need a nudge.

[dry run -> fabrikam-deal] Deal Nudge: *Fabrikam Inc - Pilot* has been in *Assessment* for 50 days (limit 30, 20 over). Owner: Meera S. Please update the next step or move the deal to the right stage.
[dry run -> tailspin-deal] Deal Nudge: *Tailspin Toys - New Logo* has been in *Proposal* for 38 days (limit 21, 17 over). Owner: Asha R. ...
```

## Run it

Needs Python 3.10+. No third-party packages.

```bash
# Dry run on the sample data
python deal_nudge.py --today 2026-12-09

# Send to one Google Chat space
export DEAL_NUDGE_WEBHOOK="https://chat.googleapis.com/v1/spaces/.../messages?key=...&token=..."
python deal_nudge.py --send

# Send each deal to its own space (JSON: {"space-name": "webhook-url"})
python deal_nudge.py --spaces spaces.json --send
```

### Input format

`sample_data/deals.csv`:

| column | example |
|---|---|
| deal_id | D-1001 |
| deal_name | Northwind Traders - Platform |
| owner | Asha R |
| stage | Discovery |
| stage_entered_date | 2026-11-10 |
| amount | 42000 |
| space | northwind-deal |

Stages that have no limit in the config (for example Closed Won) are skipped.

## Tests

```bash
pip install pytest
python -m pytest -q
```

## How it can be scheduled

Run it once a day with cron, GitHub Actions, or Google Cloud Scheduler. In production I fed it from the CRM's deal data instead of a CSV.

## Tech

Python standard library, Google Chat incoming webhooks.
