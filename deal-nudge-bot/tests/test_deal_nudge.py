import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deal_nudge import Deal, find_stalled_deals, format_message, group_by_space, load_deals  # noqa: E402

LIMITS = {"Discovery": 14, "SQL": 21, "Assessment": 30, "Proposal": 21}
TODAY = date(2026, 12, 9)


def make_deal(stage, entered, name="Test Deal", space="s1", amount=1000):
    return Deal("D-1", name, "Owner", stage, entered, amount, space)


def test_flags_deal_over_limit():
    deal = make_deal("Discovery", date(2026, 11, 10))  # 29 days
    nudges = find_stalled_deals([deal], LIMITS, TODAY)
    assert len(nudges) == 1
    assert nudges[0].days_in_stage == 29
    assert nudges[0].days_over == 15


def test_deal_exactly_at_limit_is_not_flagged():
    deal = make_deal("Discovery", date(2026, 11, 25))  # 14 days
    assert find_stalled_deals([deal], LIMITS, TODAY) == []


def test_stage_without_limit_is_ignored():
    deal = make_deal("Closed Won", date(2026, 1, 1))
    assert find_stalled_deals([deal], LIMITS, TODAY) == []


def test_most_overdue_first():
    a = make_deal("SQL", date(2026, 11, 8), name="A")         # 31 days, 10 over
    b = make_deal("Assessment", date(2026, 10, 20), name="B")  # 50 days, 20 over
    nudges = find_stalled_deals([a, b], LIMITS, TODAY)
    assert [n.deal.name for n in nudges] == ["B", "A"]


def test_message_mentions_stage_owner_and_days():
    deal = make_deal("Proposal", date(2026, 11, 1), name="Tailspin Toys")
    message = format_message(find_stalled_deals([deal], LIMITS, TODAY)[0])
    assert "Tailspin Toys" in message
    assert "Proposal" in message
    assert "38 days" in message
    assert "Owner: Owner" in message


def test_group_by_space():
    d1 = make_deal("SQL", date(2026, 11, 1), space="x")
    d2 = make_deal("SQL", date(2026, 11, 1), space="y")
    grouped = group_by_space(find_stalled_deals([d1, d2], LIMITS, TODAY))
    assert set(grouped) == {"x", "y"}


def test_sample_data_loads():
    deals = load_deals(Path(__file__).resolve().parents[1] / "sample_data" / "deals.csv")
    assert len(deals) == 8
    assert find_stalled_deals(deals, LIMITS, TODAY)
