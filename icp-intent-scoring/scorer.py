"""ICP & intent scoring: rank a list of target accounts by how well they fit the
ideal customer profile (ICP) and how strong their buying signals are.

Every score comes with the evidence behind it, so a rep can see *why* an
account is Tier 1 before reaching out.
"""

from __future__ import annotations

import argparse
import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

SIGNAL_LABELS = {
    "cloud_migration": "Cloud migration in the news",
    "finops_hiring": "Hiring for FinOps / cloud cost roles",
    "recent_funding": "Raised funding in the last 12 months",
    "champion_job_change": "A past champion joined this company",
}


@dataclass
class Account:
    company: str
    domain: str
    industry: str
    employees: int
    business_model: str
    cloud_provider: str
    signals: dict[str, bool]
    website_visits_30d: int


@dataclass
class ScoredAccount:
    account: Account
    icp_score: int
    intent_score: int
    tier: str
    evidence: list[str] = field(default_factory=list)

    @property
    def priority(self) -> int:
        # Weighted blend used only for sorting within a tier.
        return round(self.icp_score * 0.5 + self.intent_score * 0.5)


def _flag(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def load_accounts(path: str | Path) -> list[Account]:
    accounts = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            accounts.append(Account(
                company=row["company"].strip(),
                domain=row["domain"].strip(),
                industry=row["industry"].strip(),
                employees=int(row["employees"] or 0),
                business_model=row["business_model"].strip(),
                cloud_provider=row["cloud_provider"].strip() or "Unknown",
                signals={key: _flag(row.get(f"signal_{key}", "")) for key in SIGNAL_LABELS},
                website_visits_30d=int(row.get("website_visits_30d") or 0),
            ))
    return accounts


def load_config(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def icp_score(acc: Account, cfg: dict) -> tuple[int, list[str]]:
    c = cfg["icp"]
    evidence = []
    score = 0

    cloud_pts = c["cloud_points"].get(acc.cloud_provider, 0)
    score += cloud_pts
    evidence.append(f"Cloud: {acc.cloud_provider} (+{cloud_pts})")

    if acc.industry in c["target_industries"]:
        score += c["industry_points"]
        evidence.append(f"Target industry: {acc.industry} (+{c['industry_points']})")
    else:
        evidence.append(f"Industry outside target list: {acc.industry} (+0)")

    for band in c["employee_bands"]:
        if band["min"] <= acc.employees <= band["max"]:
            score += band["points"]
            evidence.append(f"{acc.employees:,} employees (+{band['points']})")
            break
    else:
        evidence.append(f"{acc.employees:,} employees, below target size (+0)")

    if acc.business_model.upper() == "B2B":
        score += c["b2b_points"]
        evidence.append(f"B2B (+{c['b2b_points']})")

    return min(score, 100), evidence


def intent_score(acc: Account, cfg: dict) -> tuple[int, list[str]]:
    c = cfg["intent"]
    evidence = []
    score = 0
    for key, pts in c["signal_points"].items():
        if acc.signals.get(key):
            score += pts
            evidence.append(f"{SIGNAL_LABELS[key]} (+{pts})")
    visit_pts = min(acc.website_visits_30d * c["website_visit_points"], c["website_visit_cap"])
    if visit_pts:
        score += visit_pts
        evidence.append(f"{acc.website_visits_30d} website visits in 30 days (+{visit_pts})")
    return min(score, 100), evidence


def assign_tier(icp: int, intent: int, cfg: dict) -> str:
    for tier in cfg["tiers"]:
        if icp >= tier["min_icp"] and intent >= tier["min_intent"]:
            return tier["name"]
    return cfg["tiers"][-1]["name"]


def score_accounts(accounts: list[Account], cfg: dict) -> list[ScoredAccount]:
    tier_order = {t["name"]: i for i, t in enumerate(cfg["tiers"])}
    scored = []
    for acc in accounts:
        icp, icp_ev = icp_score(acc, cfg)
        intent, intent_ev = intent_score(acc, cfg)
        scored.append(ScoredAccount(acc, icp, intent, assign_tier(icp, intent, cfg), icp_ev + intent_ev))
    return sorted(scored, key=lambda s: (tier_order[s.tier], -s.priority, s.account.company))


def write_csv(scored: list[ScoredAccount], path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["rank", "company", "domain", "tier", "icp_score", "intent_score", "evidence"])
        for i, s in enumerate(scored, 1):
            w.writerow([i, s.account.company, s.account.domain, s.tier,
                        s.icp_score, s.intent_score, " | ".join(s.evidence)])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score accounts on ICP fit and buying intent.")
    parser.add_argument("--input", default="sample_data/companies.csv")
    parser.add_argument("--config", default="config/scoring_config.json")
    parser.add_argument("--output", default="output/scored_accounts.csv")
    parser.add_argument("--top", type=int, default=10, help="Rows to print")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    scored = score_accounts(load_accounts(args.input), cfg)
    write_csv(scored, args.output)

    print(f"{'#':>2}  {'Company':<24} {'Tier':<7} {'ICP':>4} {'Intent':>6}")
    for i, s in enumerate(scored[: args.top], 1):
        print(f"{i:>2}  {s.account.company:<24} {s.tier:<7} {s.icp_score:>4} {s.intent_score:>6}")
    print(f"\nScored {len(scored)} accounts. Full results with evidence: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
