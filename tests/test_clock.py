"""Half past midnight in Zagreb is already the next day, while UTC still says yesterday."""

from datetime import UTC, date, datetime

from finance_tracker.clock import today_in_zagreb


def test_after_midnight_in_zagreb_is_the_next_day():
    assert today_in_zagreb(datetime(2026, 9, 23, 22, 30, tzinfo=UTC)) == date(2026, 9, 24)


def test_winter_time_moves_the_boundary_to_23_utc():
    assert today_in_zagreb(datetime(2026, 12, 31, 22, 59, tzinfo=UTC)) == date(2026, 12, 31)
    assert today_in_zagreb(datetime(2026, 12, 31, 23, 0, tzinfo=UTC)) == date(2027, 1, 1)
