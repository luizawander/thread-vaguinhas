from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Garante que `src/` esteja no sys.path mesmo executando `python run.py` diretamente
SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import uvicorn

from vagas.config import AppConfig
from vagas.scanner import JobScanner
from vagas.sources.registry import DEFAULT_SOURCE_REGISTRY
from vagas.web.app import create_app


def main() -> None:
    source_choices = DEFAULT_SOURCE_REGISTRY.cli_choices(include_all=True)
    default_window_source = (
        DEFAULT_SOURCE_REGISTRY.names()[0] if DEFAULT_SOURCE_REGISTRY.names() else "all"
    )

    parser = argparse.ArgumentParser(
        description="Thread de Vaguinhas (@HTMLUIZA) - Estágio, Trainee e Júnior (Ciclo Terça ↔ Sexta)"
    )
    sub = parser.add_subparsers(dest="command")

    # Comando web (padrão)
    web_cmd = sub.add_parser("web", help="Inicia a interface web local de curadoria")
    web_cmd.add_argument("--host", default="127.0.0.1")
    web_cmd.add_argument("--port", type=int, default=8000)

    # Comando scan (CLI)
    scan_cmd = sub.add_parser("scan", help="Executa uma varredura diretamente pelo terminal")
    scan_cmd.add_argument(
        "--source",
        choices=source_choices,
        default="all",
        help=f"Fonte para varrer ({', '.join(source_choices)})",
    )
    scan_cmd.add_argument(
        "--mode",
        choices=("auto", "cycle", "custom"),
        default="auto",
        help="auto = desde última busca oficial; cycle = ciclo Terça/Sexta; custom = últimas N horas",
    )
    scan_cmd.add_argument("--hours", type=float, default=None, help="Horas (usado com --mode custom)")
    scan_cmd.add_argument(
        "--test-run",
        action="store_true",
        help="Não marca como busca oficial (não avança o ponteiro da janela Terça/Sexta)",
    )
    scan_cmd.add_argument("--pages", type=int, default=2, help="Páginas por query (1-5)")
    scan_cmd.add_argument(
        "--no-details",
        action="store_true",
        help="Não busca página de detalhes de cada vaga no LinkedIn",
    )

    # Comando window (preview)
    win_cmd = sub.add_parser("window", help="Mostra qual janela será usada na próxima varredura")
    win_cmd.add_argument("--source", choices=source_choices, default=default_window_source)
    win_cmd.add_argument("--mode", choices=("auto", "cycle", "custom"), default="auto")
    win_cmd.add_argument("--hours", type=float, default=None)

    args = parser.parse_args()
    command = args.command or "web"

    if command == "window":
        scanner = JobScanner()
        src = None if args.source == "all" else args.source
        win = scanner.preview_window(mode=args.mode, custom_hours=args.hours, source=src)
        print(f"Fonte:   {args.source}")
        print(f"Modo:    {win.mode}")
        print(f"Janela:  {win.label}")
        print(f"Início:  {win.start.isoformat()}")
        print(f"Fim:     {win.end.isoformat()}")
        print(f"Duração: {round(win.duration_seconds / 3600, 2)}h ({win.duration_seconds}s)")
        return

    if command == "scan":
        cfg = AppConfig().with_scan_overrides(
            pages_per_query=args.pages,
            fetch_details=not args.no_details,
        )
        scanner = JobScanner(config=cfg)
        source_names = None if args.source == "all" else [args.source]
        win = scanner.preview_window(
            mode=args.mode,
            custom_hours=args.hours,
            source=None if args.source == "all" else args.source,
        )
        print(f"[Fonte: {args.source}] [Janela] {win.label} ({round(win.duration_seconds / 3600, 2)}h)")
        run = scanner.run_scan(
            mode=args.mode,
            custom_hours=args.hours,
            is_official=not args.test_run,
            source_names=source_names,
            on_progress=lambda msg: print(f"  -> {msg}"),
        )
        print(
            f"\nResumo (#{run.id}): {run.total_new} novas | "
            f"{run.total_duplicates} duplicadas | "
            f"{run.total_filtered_out} filtradas | "
            f"{run.total_fetched} brutas"
        )
        return

    # web
    host = getattr(args, "host", "127.0.0.1")
    port = getattr(args, "port", 8000)
    print(f"Abrindo Thread de Vaguinhas em http://{host}:{port}")
    uvicorn.run(create_app(), host=host, port=port)


if __name__ == "__main__":
    main()
