from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import DEFAULT_INITIAL_LOOKBACK_HOURS, TZ
from .models import PublishedPrecision, ScanWindow

WEEKDAY_NAMES_PT = {
    0: "Segunda",
    1: "Terça",
    2: "Quarta",
    3: "Quinta",
    4: "Sexta",
    5: "Sábado",
    6: "Domingo",
}


def ensure_tz(dt: datetime, tz: ZoneInfo = TZ) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def format_window_label(start: datetime, end: datetime, tz: ZoneInfo = TZ) -> str:
    s = ensure_tz(start, tz)
    e = ensure_tz(end, tz)
    s_day = WEEKDAY_NAMES_PT[s.weekday()]
    e_day = WEEKDAY_NAMES_PT[e.weekday()]
    return f"{s_day} ({s.strftime('%d/%m %H:%M')}) -> {e_day} ({e.strftime('%d/%m %H:%M')})"


def compute_scan_window(
    now: datetime | None = None,
    last_run_end: datetime | None = None,
    mode: str = "auto",
    custom_hours: float | None = None,
    custom_start: datetime | None = None,
    tz: ZoneInfo = TZ,
    initial_lookback_hours: int = DEFAULT_INITIAL_LOOKBACK_HOURS,
) -> ScanWindow:
    """Calcula a janela exata [start, end] para a varredura de vagas.

    Modos:
    - "auto": usa o horário final da última varredura oficial como início.
      Se não houver execução anterior, busca nas últimas `initial_lookback_hours` horas.
    - "custom": usa `custom_start` ou `now - timedelta(hours=custom_hours)`.
    """
    end = ensure_tz(now or datetime.now(tz), tz)

    if mode == "custom":
        if custom_start is not None:
            start = ensure_tz(custom_start, tz)
        elif custom_hours is not None and custom_hours > 0:
            start = end - timedelta(hours=custom_hours)
        else:
            start = end - timedelta(hours=24)
        if start >= end:
            start = end - timedelta(hours=1)
        return ScanWindow(
            start=start,
            end=end,
            mode="custom",
            label=f"Personalizada: {format_window_label(start, end, tz)}",
        )

    # Modo "auto" (padrão)
    if last_run_end is not None:
        start = ensure_tz(last_run_end, tz)
        if start < end:
            return ScanWindow(
                start=start,
                end=end,
                mode="auto",
                label=format_window_label(start, end, tz),
            )

    # Primeira execução (ou last_run_end inválido): fallback para as últimas N horas
    start = end - timedelta(hours=initial_lookback_hours)
    return ScanWindow(
        start=start,
        end=end,
        mode="auto",
        label=f"1ª busca (últimas {initial_lookback_hours}h): {format_window_label(start, end, tz)}",
    )


def is_published_within_window(
    published_at: datetime | None,
    precision: PublishedPrecision,
    window: ScanWindow,
    tz: ZoneInfo = TZ,
) -> bool:
    """Verifica se a data de publicação de uma vaga está dentro da janela.

    Para datas com granularidade apenas de dia (`PublishedPrecision.DATE`),
    aceita qualquer dia entre `window.start.date()` e `window.end.date()` inclusive;
    a deduplicação no SQLite garante que vagas já capturadas na busca anterior
    não voltem a aparecer como novas.
    """
    if published_at is None or precision == PublishedPrecision.UNKNOWN:
        return True

    pub = ensure_tz(published_at, tz)
    start = ensure_tz(window.start, tz)
    end = ensure_tz(window.end, tz)

    if precision == PublishedPrecision.DATE:
        return start.date() <= pub.date() <= end.date()

    # EXACT ou RELATIVE: tolerância pequena de 10 min para arredondamento de "há X horas"
    tolerance = timedelta(minutes=10)
    return (start - tolerance) <= pub <= (end + tolerance)
