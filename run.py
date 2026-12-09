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
        description="Thread de Vaguinhas (@HTMLUIZA) - Estágio, Trainee e Júnior em Tech"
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
        choices=("auto", "custom"),
        default="auto",
        help="auto = desde última busca oficial (ou últimas 72h na 1ª busca); custom = últimas N horas",
    )
    scan_cmd.add_argument("--hours", type=float, default=None, help="Horas (usado com --mode custom)")
    scan_cmd.add_argument(
        "--test-run",
        action="store_true",
        help="Não marca como busca oficial (não avança o ponteiro da janela de busca)",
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
    win_cmd.add_argument("--mode", choices=("auto", "custom"), default="auto")
    win_cmd.add_argument("--hours", type=float, default=None)

    # Comando medallion (resumo Bronze -> Silver -> Gold)
    med_cmd = sub.add_parser("medallion", help="Exibe o resumo das camadas Bronze, Silver e Gold")
    med_cmd.add_argument("--source", choices=source_choices, default="all")

    # Comando reprocess (replay offline Bronze -> Silver -> Gold)
    rep_cmd = sub.add_parser(
        "reprocess",
        help="Reprocessa offline a camada Bronze -> Silver aplicando os filtros atuais sem refazer scraping",
    )
    rep_cmd.add_argument("--source", choices=source_choices, default="all")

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

    if command == "medallion":
        scanner = JobScanner()
        summary = scanner.storage.get_medallion_summary(source=args.source)
        bronze = summary["bronze"]
        silver = summary["silver"]
        gold = summary["gold"]
        print(f"=== Arquitetura Medallion ({summary['source']}) ===")
        print(f"BRONZE (raw append-only): {bronze['total']} registros | por status: {bronze['by_processing_status']}")
        print(f"SILVER (limpas & dedup):  {silver['total']} vagas | com linhagem Bronze: {silver['with_bronze_lineage']}")
        print(f"GOLD   (thread ready):    {gold['thread_ready_jobs']} vagas prontas para curadoria/thread")
        if gold["quality_funnel"]:
            print("\nFunil de Qualidade ETL (gold_etl_quality_funnel):")
            for row in gold["quality_funnel"]:
                print(
                    f"  - {row['source']:10s} | bronze={row['bronze_total']:4d} | aceitas={row['accepted']:3d} "
                    f"({row['yield_rate_pct']}%) | dup_id={row['duplicate_id']} | "
                    f"dup_cross={row['duplicate_cross_source']} | non_tech={row['non_tech']} | "
                    f"wrong_level={row['wrong_level']} | out_of_window={row['out_of_window']}"
                )
        return

    if command == "reprocess":
        scanner = JobScanner()
        src = None if args.source == "all" else args.source
        result = scanner.reprocess_from_bronze(source=src)
        print(
            f"Reprocessamento offline Bronze -> Silver concluído: "
            f"{result['promoted_to_silver']} promovidas | "
            f"{result['reprocessed']} reavaliadas | "
            f"{result['still_filtered']} ainda filtradas | "
            f"{result['already_in_silver']} já na Silver"
        )
        return

    # web
    host = getattr(args, "host", "127.0.0.1")
    port = getattr(args, "port", 8000)
    print(f"Abrindo Thread de Vaguinhas em http://{host}:{port}")
    uvicorn.run(create_app(), host=host, port=port)


if __name__ == "__main__":
    main()
