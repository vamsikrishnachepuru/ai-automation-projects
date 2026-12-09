import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scorer import (  # noqa: E402
    Account, assign_tier, icp_score, intent_score, load_accounts, load_config, score_accounts,
)

CFG = load_config(ROOT / "config" / "scoring_config.json")


def make(cloud="Azure", industry="Software", employees=1000, model="B2B", visits=0, **signals):
    base = {"cloud_migration": False, "finops_hiring": False,
            "recent_funding": False, "champion_job_change": False}
    base.update(signals)
    return Account("Test Co", "test.example", industry, employees, model, cloud, base, visits)


def test_perfect_icp_fit_scores_100():
    score, evidence = icp_score(make(), CFG)
    assert score == 100
    assert any("Azure" in e for e in evidence)


def test_poor_icp_fit():
    score, _ = icp_score(make(cloud="Unknown", industry="Media", employees=20, model="B2C"), CFG)
    assert score == 0


def test_intent_signals_add_up_and_visits_are_capped():
    acc = make(cloud_migration=True, champion_job_change=True, visits=500)
    score, evidence = intent_score(acc, CFG)
    assert score == 25 + 25 + 15
    assert any("champion" in e.lower() for e in evidence)


def test_tiers():
    assert assign_tier(80, 60, CFG) == "Tier 1"
    assert assign_tier(80, 30, CFG) == "Tier 2"
    assert assign_tier(40, 90, CFG) == "Tier 3"


def test_ranking_puts_tier_1_first():
    scored = score_accounts(load_accounts(ROOT / "sample_data" / "companies.csv"), CFG)
    assert scored[0].tier == "Tier 1"
    tiers = [s.tier for s in scored]
    assert tiers == sorted(tiers)
    assert all(s.evidence for s in scored)
