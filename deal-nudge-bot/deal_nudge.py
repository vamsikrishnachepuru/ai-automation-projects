"""Deal Nudge: flag deals that have sat in a pipeline stage past its time limit.

Reads deals from a CSV export, compares how long each deal has been in its
current stage against a per-stage limit, and posts a nudge to the deal's
Google Chat space (or prints it in dry-run mode).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.request
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

DATE_FORMAT = "%Y-%m-%d"


@dataclass(frozen=True)
class Deal:
    deal_id: str
    name: str
    owner: str
    stage: str
    stage_entered: date
    amount: float
    space: str


@dataclass(frozen=True)
class Nudge:
    deal: Deal
    days_in_stage: int
    limit_days: int

    @property
    def days_over(self) -> int:
        return self.days_in_stage - self.limit_days


def parse_date(value: str) -> date:
    return datetime.strptime(value.strip(), DATE_FORMAT).date()


def load_deals(path: str | Path) -> list[Deal]:
    """Load deals from a CSV with columns:
    deal_id, deal_name, owner, stage, stage_entered_date, amount, space
    """
    deals = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            deals.append(
                Deal(
                    deal_id=row["deal_id"].strip(),
                    name=row["deal_name"].strip(),
                    owner=row["owner"].strip(),
                    stage=row["stage"].strip(),
                    stage_entered=parse_date(row["stage_entered_date"]),
                    amount=float(row.get("amount") or 0),
                    space=(row.get("space") or "default").strip() or "default",
                )
            )
    return deals


def load_limits(path: str | Path) -> dict[str, int]:
    """Load {stage name: max days allowed in that stage}."""
    with open(path, encoding="utf-8") as f:
        limits = json.load(f)
    return {stage: int(days) for stage, days in limits.items()}


def find_stalled_deals(
    deals: list[Deal], limits: dict[str, int], today: date
) -> list[Nudge]:
    """Return deals whose time in stage is strictly greater than the stage limit.

    Stages without a limit (for example Closed Won / Closed Lost) are ignored.
    Results are sorted with the most overdue deal first.
    """
    nudges = []
    for deal in deals:
        limit = limits.get(deal.stage)
        if limit is None:
            continue
        days_in_stage = (today - deal.stage_entered).days
        if days_in_stage > limit:
            nudges.append(Nudge(deal, days_in_stage, limit))
    return sorted(nudges, key=lambda n: (-n.days_over, -n.deal.amount))


def format_message(nudge: Nudge) -> str:
    d = nudge.deal
    return (
        f"Deal Nudge: *{d.name}* has been in *{d.stage}* for "
        f"{nudge.days_in_stage} days (limit {nudge.limit_days}, "
        f"{nudge.days_over} over). Owner: {d.owner}. "
        "Please update the next step or move the deal to the right stage."
    )


def group_by_space(nudges: list[Nudge]) -> dict[str, list[Nudge]]:
    grouped: dict[str, list[Nudge]] = defaultdict(list)
    for n in nudges:
        grouped[n.deal.space].append(n)
    return dict(grouped)


def post_to_google_chat(webhook_url: str, text: str) -> None:
    """Send a plain-text message to a Google Chat incoming webhook."""
    body = json.dumps({"text": text}).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=body,
        headers={"Content-Type": "application/json; charset=UTF-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        resp.read()


def resolve_webhook(space: str, spaces: dict[str, str], default: str | None) -> str | None:
    return spaces.get(space) or default


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Flag deals stuck too long in a pipeline stage.")
    parser.add_argument("--deals", default="sample_data/deals.csv", help="Deals CSV export")
    parser.add_argument("--limits", default="config/stage_limits.json", help="Stage limits JSON")
    parser.add_argument("--today", help="Override today's date (YYYY-MM-DD), useful for testing")
    parser.add_argument("--spaces", help="JSON file mapping space name to Google Chat webhook URL")
    parser.add_argument(
        "--webhook",
        default=os.environ.get("DEAL_NUDGE_WEBHOOK"),
        help="Fallback Google Chat webhook (or set DEAL_NUDGE_WEBHOOK)",
    )
    parser.add_argument("--send", action="store_true", help="Actually post to Google Chat (default is dry run)")
    args = parser.parse_args(argv)

    today = parse_date(args.today) if args.today else date.today()
    deals = load_deals(args.deals)
    limits = load_limits(args.limits)
    spaces = {}
    if args.spaces:
        with open(args.spaces, encoding="utf-8") as f:
            spaces = json.load(f)

    nudges = find_stalled_deals(deals, limits, today)
    print(f"Checked {len(deals)} deals on {today}: {len(nudges)} need a nudge.\n")

    for space, items in group_by_space(nudges).items():
        webhook = resolve_webhook(space, spaces, args.webhook)
        for nudge in items:
            message = format_message(nudge)
            if args.send and webhook:
                post_to_google_chat(webhook, message)
                print(f"[sent -> {space}] {message}")
            else:
                print(f"[dry run -> {space}] {message}")

    if args.send and not (args.webhook or spaces):
        print("\nNo webhook configured, so nothing was sent.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
