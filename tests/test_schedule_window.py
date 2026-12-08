from datetime import datetime, timedelta

from vagas.config import DEFAULT_INITIAL_LOOKBACK_HOURS, TZ
from vagas.models import PublishedPrecision
from vagas.schedule_window import (
    compute_scan_window,
    is_published_within_window,
)


def test_first_auto_window_uses_default_lookback_hours():
    now = datetime(2026, 12, 8, 10, 30, tzinfo=TZ)
    win = compute_scan_window(now=now, last_run_end=None, mode="auto")
    assert win.mode == "auto"
    assert win.end == now
    assert win.start == now - timedelta(hours=DEFAULT_INITIAL_LOOKBACK_HOURS)
    assert f"últimas {DEFAULT_INITIAL_LOOKBACK_HOURS}h" in win.label


def test_custom_window_uses_requested_hours():
    now = datetime(2026, 12, 8, 10, 30, tzinfo=TZ)
    win = compute_scan_window(now=now, mode="custom", custom_hours=24)
    assert win.mode == "custom"
    assert win.start == now - timedelta(hours=24)
    assert win.end == now
    assert win.label.startswith("Personalizada:")


def test_auto_window_chains_exact_timestamps_across_runs():
    first_run = datetime(2026, 12, 4, 14, 20, tzinfo=TZ)
    second_run = datetime(2026, 12, 8, 9, 45, tzinfo=TZ)

    win = compute_scan_window(now=second_run, last_run_end=first_run, mode="auto")
    assert win.start == first_run
    assert win.end == second_run

    third_run = datetime(2026, 12, 11, 15, 10, tzinfo=TZ)
    win2 = compute_scan_window(now=third_run, last_run_end=second_run, mode="auto")
    assert win2.start == second_run
    assert win2.end == third_run


def test_is_published_within_window():
    win = compute_scan_window(
        now=datetime(2026, 12, 8, 10, 0, tzinfo=TZ),
        last_run_end=datetime(2026, 12, 4, 10, 0, tzinfo=TZ),
        mode="auto",
    )

    inside = datetime(2026, 12, 6, 15, 0, tzinfo=TZ)
    before = datetime(2026, 12, 3, 20, 0, tzinfo=TZ)
    same_start_day_date_only = datetime(2026, 12, 4, 0, 0, tzinfo=TZ)

    assert is_published_within_window(inside, PublishedPrecision.RELATIVE, win) is True
    assert is_published_within_window(before, PublishedPrecision.RELATIVE, win) is False
    assert is_published_within_window(same_start_day_date_only, PublishedPrecision.DATE, win) is True
