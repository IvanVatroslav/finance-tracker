from datetime import date
from decimal import Decimal

from finance_tracker.llm import parse_json
from finance_tracker.recap.compose import prompt_text
from finance_tracker.recap.monthly import _balance_block, previous_month
from finance_tracker.recap.rows import rounded


def test_prompt_has_version_and_structure():
    text, version = prompt_text()
    assert version.startswith("v")
    for heading in ("## Ukratko", "## Anomalije", "## Treba pogledati"):
        assert heading in text


def test_previous_month():
    assert previous_month(date(2026, 9, 21)) == date(2026, 8, 1)
    assert previous_month(date(2026, 1, 5)) == date(2025, 12, 1)


def test_rounded_rounds_money():
    assert rounded(Decimal("12.345")) == 12.35 or rounded(Decimal("12.345")) == 12.34  # banker's
    assert rounded(0.123456) == 0.12
    assert rounded(None) is None
    assert rounded("x") == "x"
    assert rounded(3) == 3


def test_parse_json_tolerates_fences():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('{"a": 1}') == {"a": 1}


def test_recap_schedule_rules():
    from finance_tracker.recap.schedule import RecapSchedule, croatian_holidays, is_due, recap_date

    assert date(2026, 4, 5) in croatian_holidays(2026)  # Easter 2026
    assert date(2026, 4, 6) in croatian_holidays(2026) and date(2026, 6, 4) in croatian_holidays(
        2026
    )
    # November 2026: the 1st is a Sunday and All Saints; first working day is Monday the 2nd
    assert recap_date(RecapSchedule("first_workday"), date(2026, 11, 1)) == date(2026, 11, 2)
    # January 2027: the 1st is a holiday (Friday), the 4th is the first working day
    assert recap_date(RecapSchedule("first_workday"), date(2027, 1, 1)) == date(2027, 1, 4)
    assert recap_date(RecapSchedule("day", day=10), date(2026, 10, 1)) == date(2026, 10, 10)
    s = RecapSchedule("first_workday", hour=17)
    assert not is_due(s, date(2026, 11, 1), 17)
    assert not is_due(s, date(2026, 11, 2), 12)
    assert is_due(s, date(2026, 11, 2), 17)
    assert is_due(s, date(2026, 11, 3), 7)  # a missed slot catches up


def _bank(end=1000.0, change=50.0):
    return [{"balance_end": end, "change_in_month": change}]


def test_no_bank_balance_means_no_line_at_all():
    assert _balance_block([], [{"total_value": 5000, "currency": "EUR"}]) is None


def test_the_bank_alone_carries_no_net_worth():
    block = _balance_block(_bank(), [])
    assert block == {"end_of_month": 1000.0, "change": 50.0}


def test_the_broker_value_is_added_beside_the_accounts():
    block = _balance_block(_bank(), [{"total_value": 5913.2, "currency": "EUR", "as_of": "x"}])
    assert block["investments"] == 5913.2
    assert block["net_worth"] == 6913.2
    # the parts stay visible: net worth never replaces the bank balance
    assert block["end_of_month"] == 1000.0


def test_a_broker_account_in_another_currency_is_left_out():
    """No FX rates yet (BACKLOG investments 4), so a USD account must not be summed as euros."""
    block = _balance_block(_bank(), [{"total_value": 5000, "currency": "USD", "as_of": "x"}])
    assert "net_worth" not in block and "investments" not in block


def test_a_broker_snapshot_without_a_value_is_left_out():
    block = _balance_block(_bank(), [{"total_value": None, "currency": "EUR", "as_of": "x"}])
    assert "net_worth" not in block
