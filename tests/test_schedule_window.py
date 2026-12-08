from datetime import datetime

from vagas.config import TZ
from vagas.models import PublishedPrecision
from vagas.schedule_window import (
    compute_scan_window,
    get_previous_posting_slot,
    is_published_within_window,
)


def test_cycle_on_tuesday_goes_back_to_friday():
    # Terça-feira 2026-12-08 10:30 BRT -> Sexta 2026-12-04 09:00 BRT
    tuesday = datetime(2026, 12, 8, 10, 30, tzinfo=TZ)
    slot, label = get_previous_posting_slot(tuesday)
    assert slot == datetime(2026, 12, 4, 9, 0, tzinfo=TZ)
    assert label == "Sexta -> Terça"


def test_cycle_on_friday_goes_back_to_tuesday():
    # Sexta-feira 2026-12-11 11:00 BRT -> Terça 2026-12-08 09:00 BRT
    friday = datetime(2026, 12, 11, 11, 0, tzinfo=TZ)
    slot, label = get_previous_posting_slot(friday)
    assert slot == datetime(2026, 12, 8, 9, 0, tzinfo=TZ)
    assert label == "Terça -> Sexta"


def test_cycle_on_monday_goes_back_to_friday():
    # Segunda-feira 2026-12-07 10:00 BRT -> Sexta 2026-12-04 09:00 BRT
    monday = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
    slot, label = get_previous_posting_slot(monday)
    assert slot == datetime(2026, 12, 4, 9, 0, tzinfo=TZ)
    assert "Sexta -> Terça" in label


def test_auto_window_chains_exact_timestamps_between_friday_and_tuesday():
    # Busca anterior ocorreu na Sexta às 14:20
    last_friday_run = datetime(2026, 12, 4, 14, 20, tzinfo=TZ)
    # Busca atual na Terça às 09:45
    tuesday_now = datetime(2026, 12, 8, 9, 45, tzinfo=TZ)

    win = compute_scan_window(now=tuesday_now, last_run_end=last_friday_run, mode="auto")
    assert win.start == last_friday_run
    assert win.end == tuesday_now
    assert "Sexta -> Terça" in win.label

    # Próxima busca na Sexta às 15:10 deve começar exatamente em Terça 09:45
    friday_now = datetime(2026, 12, 11, 15, 10, tzinfo=TZ)
    win2 = compute_scan_window(now=friday_now, last_run_end=tuesday_now, mode="auto")
    assert win2.start == tuesday_now
    assert win2.end == friday_now
    assert "Terça -> Sexta" in win2.label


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
