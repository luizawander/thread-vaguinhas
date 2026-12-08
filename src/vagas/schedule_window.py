from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import DEFAULT_CYCLE_HOUR, DEFAULT_CYCLE_MINUTE, POSTING_WEEKDAYS, TZ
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


def get_previous_posting_slot(
    now: datetime,
    tz: ZoneInfo = TZ,
    default_hour: int = DEFAULT_CYCLE_HOUR,
    default_minute: int = DEFAULT_CYCLE_MINUTE,
) -> tuple[datetime, str]:
    """Retorna o marco anterior no ciclo Terça (1) <-> Sexta (4) e um rótulo legível.

    Regras:
    - Em uma Terça: volta para a Sexta anterior (~4 dias) -> "Sexta -> Terça"
    - Em uma Sexta: volta para a Terça anterior (~3 dias) -> "Terça -> Sexta"
    - Em Quarta/Quinta: volta para a Terça desta semana -> "Terça -> Sexta (parcial)"
    - Em Sábado/Domingo/Segunda: volta para a Sexta anterior -> "Sexta -> Terça (parcial)"
    """
    current = ensure_tz(now, tz)
    weekday = current.weekday()

    if weekday == 1:  # Terça -> volta 4 dias para Sexta
        days_back = 4
        label = "Sexta -> Terça"
    elif weekday == 4:  # Sexta -> volta 3 dias para Terça
        days_back = 3
        label = "Terça -> Sexta"
    elif weekday in (2, 3):  # Quarta ou Quinta -> volta para Terça
        days_back = weekday - 1
        label = "Terça -> Sexta (parcial)"
    else:  # Sábado (5), Domingo (6), Segunda (0) -> volta para Sexta (4)
        days_back = (weekday - 4) % 7
        label = "Sexta -> Terça (parcial)"

    target_date = (current - timedelta(days=days_back)).date()
    slot = datetime(
        year=target_date.year,
        month=target_date.month,
        day=target_date.day,
        hour=default_hour,
        minute=default_minute,
        tzinfo=tz,
    )
    return slot, label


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
) -> ScanWindow:
    """Calcula a janela exata [start, end] para a varredura de vagas.

    Modos:
    - "auto": usa o horário final da última varredura oficial como início.
      Se não houver execução anterior, usa o ciclo Terça <-> Sexta.
    - "cycle": ignora buscas intermediárias e usa sempre o marco anterior Terça <-> Sexta.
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

    if mode == "cycle":
        start, cycle_name = get_previous_posting_slot(end, tz=tz)
        return ScanWindow(
            start=start,
            end=end,
            mode="cycle",
            label=f"{cycle_name} ({format_window_label(start, end, tz)})",
        )

    # Modo "auto" (padrão)
    if last_run_end is not None:
        start = ensure_tz(last_run_end, tz)
        if start < end:
            cycle_hint = ""
            if start.weekday() in POSTING_WEEKDAYS and end.weekday() in POSTING_WEEKDAYS:
                if start.weekday() == 4 and end.weekday() == 1:
                    cycle_hint = "Sexta -> Terça | "
                elif start.weekday() == 1 and end.weekday() == 4:
                    cycle_hint = "Terça -> Sexta | "
            return ScanWindow(
                start=start,
                end=end,
                mode="auto",
                label=f"{cycle_hint}{format_window_label(start, end, tz)}",
            )

    # Primeira execução (ou last_run_end inválido): fallback para o ciclo Terça <-> Sexta
    start, cycle_name = get_previous_posting_slot(end, tz=tz)
    return ScanWindow(
        start=start,
        end=end,
        mode="auto",
        label=f"{cycle_name} (1ª busca: {format_window_label(start, end, tz)})",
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
