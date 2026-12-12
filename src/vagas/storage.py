from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from datetime import datetime
from pathlib import Path

from .config import DEFAULT_DB_PATH, DEFAULT_INHIRE_TENANTS, TZ
from .models import (
    BronzeProcessingStatus,
    Job,
    JobLevel,
    JobStatus,
    PublishedPrecision,
    RawJob,
    ScanRun,
    WorkMode,
)
from .schedule_window import ensure_tz
from .text_utils import compute_job_fingerprint
from .tweet_formatter import extract_brazil_state


class JobStorage:
    def __init__(self, db_path: Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        self._init_db()

    @contextmanager
    def write_lock(self) -> Iterator[None]:
        """Serializa operações compostas de escrita/deduplicação entre threads concorrentes."""
        with self._write_lock:
            yield

    @contextmanager
    def _connect(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        lock_ctx = self._write_lock if write else nullcontext()
        with lock_ctx:
            conn = sqlite3.connect(self.db_path, timeout=15.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 15000;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_db(self) -> None:
        with self._connect(write=True) as conn:
            # WAL melhora concorrência entre varredura em background (escrita) e UI/API (leitura)
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS scan_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    window_start TEXT NOT NULL,
                    window_end TEXT NOT NULL,
                    window_mode TEXT NOT NULL,
                    window_label TEXT NOT NULL,
                    is_official INTEGER NOT NULL DEFAULT 1,
                    sources TEXT NOT NULL,
                    status TEXT NOT NULL,
                    total_fetched INTEGER NOT NULL DEFAULT 0,
                    total_new INTEGER NOT NULL DEFAULT 0,
                    total_duplicates INTEGER NOT NULL DEFAULT 0,
                    total_filtered_out INTEGER NOT NULL DEFAULT 0,
                    error_message TEXT
                );

                CREATE TABLE IF NOT EXISTS bronze_raw_jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    scan_run_id INTEGER REFERENCES scan_runs(id),
                    source TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    raw_payload TEXT NOT NULL,
                    processing_status TEXT NOT NULL DEFAULT 'pending',
                    ingested_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_bronze_run ON bronze_raw_jobs(scan_run_id);
                CREATE INDEX IF NOT EXISTS idx_bronze_source_status ON bronze_raw_jobs(source, processing_status);

                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    content_fingerprint TEXT NOT NULL DEFAULT '',
                    bronze_job_id INTEGER REFERENCES bronze_raw_jobs(id),
                    title TEXT NOT NULL,
                    company TEXT NOT NULL,
                    location TEXT NOT NULL,
                    state_uf TEXT NOT NULL DEFAULT '',
                    work_mode TEXT NOT NULL,
                    level TEXT NOT NULL,
                    tech_tags TEXT NOT NULL,
                    url TEXT NOT NULL,
                    apply_url TEXT,
                    published_at TEXT,
                    published_precision TEXT NOT NULL DEFAULT 'unknown',
                    published_raw TEXT NOT NULL DEFAULT '',
                    description_snippet TEXT NOT NULL DEFAULT '',
                    tweet_text TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'new',
                    first_seen_run_id INTEGER REFERENCES scan_runs(id),
                    first_seen_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(source, external_id)
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
                CREATE INDEX IF NOT EXISTS idx_jobs_level ON jobs(level);
                CREATE INDEX IF NOT EXISTS idx_jobs_run ON jobs(first_seen_run_id);
                CREATE INDEX IF NOT EXISTS idx_runs_status ON scan_runs(status, is_official);

                CREATE TABLE IF NOT EXISTS inhire_tenants (
                    slug TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL DEFAULT '',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                """
            )
            # Migrações idempotentes para bancos existentes (Silver lineage + UF + fingerprint)
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)").fetchall()}
            if "content_fingerprint" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN content_fingerprint TEXT NOT NULL DEFAULT ''")
            if "bronze_job_id" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN bronze_job_id INTEGER REFERENCES bronze_raw_jobs(id)")
            if "state_uf" not in cols:
                conn.execute("ALTER TABLE jobs ADD COLUMN state_uf TEXT NOT NULL DEFAULT ''")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_fingerprint ON jobs(content_fingerprint)")

            # Backfill de fingerprints e UFs vazios em registros antigos
            missing_fp = conn.execute(
                "SELECT id, company, title FROM jobs WHERE content_fingerprint = ''"
            ).fetchall()
            if missing_fp:
                conn.executemany(
                    "UPDATE jobs SET content_fingerprint = ? WHERE id = ?",
                    [(compute_job_fingerprint(r["company"], r["title"]), r["id"]) for r in missing_fp],
                )
            missing_uf = conn.execute(
                "SELECT id, location, title, work_mode FROM jobs WHERE state_uf = '' AND work_mode != 'remoto'"
            ).fetchall()
            if missing_uf:
                updates_uf = []
                for r in missing_uf:
                    uf = extract_brazil_state(r["location"], r["title"])
                    if uf:
                        updates_uf.append((uf, r["id"]))
                if updates_uf:
                    conn.executemany("UPDATE jobs SET state_uf = ? WHERE id = ?", updates_uf)

            # Camadas Silver & Gold como SQL Views (Medallion Architecture)
            conn.executescript(
                """
                DROP VIEW IF EXISTS silver_jobs;
                CREATE VIEW silver_jobs AS
                SELECT
                    id,
                    bronze_job_id,
                    first_seen_run_id,
                    source,
                    external_id,
                    content_fingerprint,
                    title,
                    company,
                    location,
                    state_uf,
                    work_mode,
                    level,
                    tech_tags,
                    url,
                    published_at,
                    status,
                    first_seen_at,
                    updated_at
                FROM jobs;

                DROP VIEW IF EXISTS gold_thread_ready_jobs;
                CREATE VIEW gold_thread_ready_jobs AS
                SELECT
                    id,
                    source,
                    level,
                    work_mode,
                    state_uf,
                    company,
                    title,
                    tweet_text,
                    url,
                    status,
                    COALESCE(published_at, first_seen_at) AS effective_published_at
                FROM jobs
                WHERE status IN ('new', 'approved')
                ORDER BY
                    CASE status WHEN 'approved' THEN 0 ELSE 1 END,
                    COALESCE(published_at, first_seen_at) DESC,
                    id DESC;

                DROP VIEW IF EXISTS gold_market_metrics;
                CREATE VIEW gold_market_metrics AS
                SELECT
                    source,
                    level,
                    work_mode,
                    CASE
                        WHEN work_mode = 'remoto' THEN 'REMOTO'
                        WHEN state_uf != '' THEN state_uf
                        ELSE 'N/I'
                    END AS region_key,
                    COUNT(*) AS total_jobs,
                    SUM(CASE WHEN status IN ('approved', 'posted') THEN 1 ELSE 0 END) AS curated_jobs
                FROM jobs
                GROUP BY source, level, work_mode, region_key;

                DROP VIEW IF EXISTS gold_etl_quality_funnel;
                CREATE VIEW gold_etl_quality_funnel AS
                SELECT
                    source,
                    COUNT(*) AS bronze_total,
                    SUM(CASE WHEN processing_status = 'accepted' THEN 1 ELSE 0 END) AS accepted,
                    SUM(CASE WHEN processing_status = 'duplicate_id' THEN 1 ELSE 0 END) AS duplicate_id,
                    SUM(CASE WHEN processing_status = 'duplicate_cross_source' THEN 1 ELSE 0 END) AS duplicate_cross_source,
                    SUM(CASE WHEN processing_status = 'out_of_window' THEN 1 ELSE 0 END) AS out_of_window,
                    SUM(CASE WHEN processing_status = 'wrong_level' THEN 1 ELSE 0 END) AS wrong_level,
                    SUM(CASE WHEN processing_status = 'non_tech' THEN 1 ELSE 0 END) AS non_tech,
                    ROUND(
                        100.0 * SUM(CASE WHEN processing_status = 'accepted' THEN 1 ELSE 0 END) / COUNT(*),
                        1
                    ) AS yield_rate_pct
                FROM bronze_raw_jobs
                GROUP BY source;
                """
            )

            # Seed inicial dos tenants do InHire apenas se a tabela estiver vazia
            count = conn.execute("SELECT COUNT(*) AS cnt FROM inhire_tenants").fetchone()["cnt"]
            if count == 0:
                now_iso = ensure_tz(datetime.now(TZ)).isoformat()
                conn.executemany(
                    "INSERT OR IGNORE INTO inhire_tenants (slug, display_name, enabled, created_at) VALUES (?, ?, 1, ?)",
                    [(slug, slug, now_iso) for slug in DEFAULT_INHIRE_TENANTS],
                )

    # ---------- Scan Runs ----------

    def create_scan_run(self, run: ScanRun) -> int:
        with self._connect(write=True) as conn:
            cur = conn.execute(
                """
                INSERT INTO scan_runs (
                    started_at, finished_at, window_start, window_end,
                    window_mode, window_label, is_official, sources, status,
                    total_fetched, total_new, total_duplicates, total_filtered_out, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.started_at.isoformat(),
                    run.finished_at.isoformat() if run.finished_at else None,
                    run.window_start.isoformat(),
                    run.window_end.isoformat(),
                    run.window_mode,
                    run.window_label,
                    1 if run.is_official else 0,
                    json.dumps(run.sources, ensure_ascii=False),
                    run.status,
                    run.total_fetched,
                    run.total_new,
                    run.total_duplicates,
                    run.total_filtered_out,
                    run.error_message,
                ),
            )
            return int(cur.lastrowid)

    def complete_scan_run(
        self,
        run_id: int,
        *,
        status: str,
        finished_at: datetime,
        total_fetched: int = 0,
        total_new: int = 0,
        total_duplicates: int = 0,
        total_filtered_out: int = 0,
        error_message: str | None = None,
    ) -> None:
        with self._connect(write=True) as conn:
            conn.execute(
                """
                UPDATE scan_runs
                SET status = ?, finished_at = ?, total_fetched = ?,
                    total_new = ?, total_duplicates = ?, total_filtered_out = ?,
                    error_message = ?
                WHERE id = ?
                """,
                (
                    status,
                    finished_at.isoformat(),
                    total_fetched,
                    total_new,
                    total_duplicates,
                    total_filtered_out,
                    error_message,
                    run_id,
                ),
            )

    def get_last_completed_run(
        self,
        official_only: bool = True,
        source: str | None = None,
    ) -> ScanRun | None:
        clauses = ["status = 'completed'"]
        params: list[object] = []
        if official_only:
            clauses.append("is_official = 1")
        if source and source != "all":
            clauses.append("sources LIKE ?")
            params.append(f'%"{source}"%')

        query = f"SELECT * FROM scan_runs WHERE {' AND '.join(clauses)} ORDER BY window_end DESC, id DESC LIMIT 1"

        with self._connect() as conn:
            row = conn.execute(query, params).fetchone()
            return self._row_to_run(row) if row else None

    def list_scan_runs(self, limit: int = 20, source: str | None = None) -> list[ScanRun]:
        clauses: list[str] = []
        params: list[object] = []
        if source and source != "all":
            clauses.append("sources LIKE ?")
            params.append(f'%"{source}"%')
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM scan_runs {where} ORDER BY id DESC LIMIT ?",
                params,
            ).fetchall()
            return [self._row_to_run(r) for r in rows]

    # ---------- Jobs ----------

    def list_external_ids_by_source(self) -> dict[str, set[str]]:
        """Retorna todos os external_ids agrupados por fonte (query leve sem limite fixo)."""
        result: dict[str, set[str]] = {}
        with self._connect() as conn:
            rows = conn.execute("SELECT source, external_id FROM jobs").fetchall()
            for r in rows:
                result.setdefault(r["source"], set()).add(r["external_id"])
        return result

    def job_exists(self, source: str, external_id: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM jobs WHERE source = ? AND external_id = ?",
                (source, external_id),
            ).fetchone()
            return row is not None

    def fingerprint_exists(self, fingerprint: str) -> bool:
        if not fingerprint:
            return False
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM jobs WHERE content_fingerprint = ? LIMIT 1",
                (fingerprint,),
            ).fetchone()
            return row is not None

    def insert_job_if_new(
        self,
        job: Job,
        run_id: int,
        now: datetime | None = None,
        *,
        dedupe_cross_source: bool = True,
    ) -> tuple[bool, int]:
        ts = ensure_tz(now or datetime.now(TZ)).isoformat()
        fingerprint = compute_job_fingerprint(job.company, job.title)
        with self._connect(write=True) as conn:
            existing = conn.execute(
                "SELECT id FROM jobs WHERE source = ? AND external_id = ?",
                (job.source, job.external_id),
            ).fetchone()
            if existing:
                return False, int(existing["id"])

            if dedupe_cross_source and fingerprint:
                existing_fp = conn.execute(
                    "SELECT id FROM jobs WHERE content_fingerprint = ? LIMIT 1",
                    (fingerprint,),
                ).fetchone()
                if existing_fp:
                    return False, int(existing_fp["id"])

            cur = conn.execute(
                """
                INSERT INTO jobs (
                    source, external_id, content_fingerprint, bronze_job_id,
                    title, company, location, state_uf, work_mode, level,
                    tech_tags, url, apply_url, published_at, published_precision,
                    published_raw, description_snippet, tweet_text, status,
                    first_seen_run_id, first_seen_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job.source,
                    job.external_id,
                    fingerprint,
                    job.bronze_job_id,
                    job.title,
                    job.company,
                    job.location,
                    job.state_uf,
                    job.work_mode.value,
                    job.level.value,
                    json.dumps(job.tech_tags, ensure_ascii=False),
                    job.url,
                    job.apply_url,
                    job.published_at.isoformat() if job.published_at else None,
                    job.published_precision.value,
                    job.published_raw,
                    job.description_snippet,
                    job.tweet_text,
                    job.status.value,
                    run_id,
                    ts,
                    ts,
                ),
            )
            return True, int(cur.lastrowid)

    def list_jobs(
        self,
        *,
        level: str | None = None,
        work_mode: str | None = None,
        status: str | None = None,
        source: str | None = None,
        run_id: int | None = None,
        search: str | None = None,
        limit: int = 300,
    ) -> list[Job]:
        clauses: list[str] = []
        params: list[object] = []

        if level and level != "all":
            clauses.append("level = ?")
            params.append(level)
        if work_mode and work_mode != "all":
            clauses.append("work_mode = ?")
            params.append(work_mode)
        if status and status != "all":
            clauses.append("status = ?")
            params.append(status)
        if source and source != "all":
            clauses.append("source = ?")
            params.append(source)
        if run_id is not None:
            clauses.append("first_seen_run_id = ?")
            params.append(run_id)
        if search:
            like = f"%{search.strip()}%"
            clauses.append("(title LIKE ? OR company LIKE ? OR location LIKE ? OR tech_tags LIKE ?)")
            params.extend([like, like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * FROM jobs
            {where}
            ORDER BY
                CASE status
                    WHEN 'new' THEN 0
                    WHEN 'approved' THEN 1
                    WHEN 'posted' THEN 2
                    ELSE 3
                END,
                COALESCE(published_at, first_seen_at) DESC,
                id DESC
            LIMIT ?
        """
        params.append(limit)

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_job(r) for r in rows]

    def get_job(self, job_id: int) -> Job | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return self._row_to_job(row) if row else None

    def update_job(
        self,
        job_id: int,
        *,
        status: JobStatus | None = None,
        tweet_text: str | None = None,
        level: JobLevel | None = None,
        work_mode: WorkMode | None = None,
    ) -> Job | None:
        updates: list[str] = []
        params: list[object] = []
        if status is not None:
            updates.append("status = ?")
            params.append(status.value)
        if tweet_text is not None:
            updates.append("tweet_text = ?")
            params.append(tweet_text)
        if level is not None:
            updates.append("level = ?")
            params.append(level.value)
        if work_mode is not None:
            updates.append("work_mode = ?")
            params.append(work_mode.value)

        if not updates:
            return self.get_job(job_id)

        updates.append("updated_at = ?")
        params.append(ensure_tz(datetime.now(TZ)).isoformat())
        params.append(job_id)

        with self._connect(write=True) as conn:
            conn.execute(f"UPDATE jobs SET {', '.join(updates)} WHERE id = ?", params)
        return self.get_job(job_id)

    def clear_approved_jobs(
        self,
        *,
        source: str | None = None,
        target_status: JobStatus = JobStatus.POSTED,
    ) -> int:
        clauses = ["status = ?"]
        params: list[object] = [target_status.value, ensure_tz(datetime.now(TZ)).isoformat(), JobStatus.APPROVED.value]
        if source and source != "all":
            clauses.append("source = ?")
            params.append(source)

        where = " AND ".join(clauses)
        with self._connect(write=True) as conn:
            cur = conn.execute(
                f"UPDATE jobs SET status = ?, updated_at = ? WHERE {where}",
                params,
            )
            return int(cur.rowcount)

    def clear_jobs(self, *, source: str | None = None) -> int:
        with self._connect(write=True) as conn:
            if source and source != "all":
                cur = conn.execute("DELETE FROM jobs WHERE source = ?", (source,))
            else:
                cur = conn.execute("DELETE FROM jobs")
            return int(cur.rowcount)

    def get_stats(self, source: str | None = None) -> dict[str, object]:
        where = ""
        params: list[object] = []
        if source and source != "all":
            where = "WHERE source = ?"
            params = [source]

        with self._connect() as conn:
            by_status = {
                r["status"]: r["cnt"]
                for r in conn.execute(
                    f"SELECT status, COUNT(*) AS cnt FROM jobs {where} GROUP BY status",
                    params,
                ).fetchall()
            }
            by_level = {
                r["level"]: r["cnt"]
                for r in conn.execute(
                    f"SELECT level, COUNT(*) AS cnt FROM jobs {where} GROUP BY level",
                    params,
                ).fetchall()
            }
            by_mode = {
                r["work_mode"]: r["cnt"]
                for r in conn.execute(
                    f"SELECT work_mode, COUNT(*) AS cnt FROM jobs {where} GROUP BY work_mode",
                    params,
                ).fetchall()
            }
            total = conn.execute(f"SELECT COUNT(*) AS cnt FROM jobs {where}", params).fetchone()["cnt"]
        return {
            "total": total,
            "by_status": by_status,
            "by_level": by_level,
            "by_work_mode": by_mode,
        }

    def get_counts_by_source(self) -> dict[str, dict[str, int]]:
        result: dict[str, dict[str, int]] = {}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT source, status, COUNT(*) AS cnt FROM jobs GROUP BY source, status"
            ).fetchall()
            for r in rows:
                src = r["source"]
                entry = result.setdefault(src, {"total": 0, "new": 0, "approved": 0, "posted": 0, "ignored": 0})
                cnt = int(r["cnt"])
                entry["total"] += cnt
                entry[r["status"]] = cnt
        return result

    # ---------- InHire Tenants ----------

    def list_inhire_tenants(self, enabled_only: bool = False) -> list[dict[str, object]]:
        where = "WHERE enabled = 1" if enabled_only else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT slug, display_name, enabled, created_at FROM inhire_tenants {where} ORDER BY slug ASC"
            ).fetchall()
            return [
                {
                    "slug": r["slug"],
                    "display_name": r["display_name"] or r["slug"],
                    "enabled": bool(r["enabled"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]

    def upsert_inhire_tenant(self, slug: str, display_name: str = "") -> dict[str, object]:
        clean = slug.strip().lower()
        now_iso = ensure_tz(datetime.now(TZ)).isoformat()
        with self._connect(write=True) as conn:
            conn.execute(
                """
                INSERT INTO inhire_tenants (slug, display_name, enabled, created_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    display_name = CASE WHEN excluded.display_name != '' THEN excluded.display_name ELSE inhire_tenants.display_name END,
                    enabled = 1
                """,
                (clean, display_name.strip() or clean, now_iso),
            )
            row = conn.execute(
                "SELECT slug, display_name, enabled, created_at FROM inhire_tenants WHERE slug = ?",
                (clean,),
            ).fetchone()
            return {
                "slug": row["slug"],
                "display_name": row["display_name"] or row["slug"],
                "enabled": bool(row["enabled"]),
                "created_at": row["created_at"],
            }

    def delete_inhire_tenant(self, slug: str) -> bool:
        clean = slug.strip().lower()
        with self._connect(write=True) as conn:
            cur = conn.execute("DELETE FROM inhire_tenants WHERE slug = ?", (clean,))
            return cur.rowcount > 0

    # ---------- Medallion: Bronze Layer & Gold Analytics ----------

    def insert_bronze_job(
        self,
        raw: RawJob,
        run_id: int,
        *,
        processing_status: BronzeProcessingStatus = BronzeProcessingStatus.PENDING,
        ingested_at: datetime | None = None,
    ) -> int:
        ts = ensure_tz(ingested_at or datetime.now(TZ)).isoformat()
        payload_json = json.dumps(raw.to_raw_payload(), ensure_ascii=False)
        with self._connect(write=True) as conn:
            cur = conn.execute(
                """
                INSERT INTO bronze_raw_jobs (
                    scan_run_id, source, external_id, title, company,
                    raw_payload, processing_status, ingested_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    raw.source,
                    raw.external_id,
                    raw.title,
                    raw.company,
                    payload_json,
                    processing_status.value,
                    ts,
                ),
            )
            return int(cur.lastrowid)

    def update_bronze_status(
        self,
        bronze_id: int,
        processing_status: BronzeProcessingStatus,
    ) -> None:
        with self._connect(write=True) as conn:
            conn.execute(
                "UPDATE bronze_raw_jobs SET processing_status = ? WHERE id = ?",
                (processing_status.value, bronze_id),
            )

    def list_bronze_records(
        self,
        *,
        source: str | None = None,
        processing_status: str | None = None,
        limit: int = 2000,
    ) -> list[dict[str, object]]:
        clauses: list[str] = []
        params: list[object] = []
        if source and source != "all":
            clauses.append("source = ?")
            params.append(source)
        if processing_status and processing_status != "all":
            clauses.append("processing_status = ?")
            params.append(processing_status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM bronze_raw_jobs {where} ORDER BY id ASC LIMIT ?",
                params,
            ).fetchall()
            return [
                {
                    "id": int(r["id"]),
                    "scan_run_id": r["scan_run_id"],
                    "source": r["source"],
                    "external_id": r["external_id"],
                    "title": r["title"],
                    "company": r["company"],
                    "raw_payload": json.loads(r["raw_payload"]),
                    "processing_status": r["processing_status"],
                    "ingested_at": r["ingested_at"],
                }
                for r in rows
            ]

    def get_medallion_summary(self, source: str | None = None) -> dict[str, object]:
        src_filter = None if not source or source == "all" else source
        where_src = "WHERE source = ?" if src_filter else ""
        params: list[object] = [src_filter] if src_filter else []

        with self._connect() as conn:
            bronze_total = int(
                conn.execute(f"SELECT COUNT(*) AS cnt FROM bronze_raw_jobs {where_src}", params).fetchone()["cnt"]
            )
            bronze_by_status = {
                r["processing_status"]: int(r["cnt"])
                for r in conn.execute(
                    f"SELECT processing_status, COUNT(*) AS cnt FROM bronze_raw_jobs {where_src} GROUP BY processing_status",
                    params,
                ).fetchall()
            }
            silver_total = int(
                conn.execute(f"SELECT COUNT(*) AS cnt FROM silver_jobs {where_src}", params).fetchone()["cnt"]
            )
            silver_with_lineage = int(
                conn.execute(
                    f"SELECT COUNT(*) AS cnt FROM silver_jobs {'WHERE source = ? AND' if src_filter else 'WHERE'} bronze_job_id IS NOT NULL",
                    params,
                ).fetchone()["cnt"]
            )
            gold_thread_ready = int(
                conn.execute(
                    f"SELECT COUNT(*) AS cnt FROM gold_thread_ready_jobs {where_src}",
                    params,
                ).fetchone()["cnt"]
            )
            funnel_rows = conn.execute(
                f"SELECT * FROM gold_etl_quality_funnel {where_src} ORDER BY source ASC",
                params,
            ).fetchall()
            market_rows = conn.execute(
                f"""
                SELECT source, level, work_mode, region_key, total_jobs, curated_jobs
                FROM gold_market_metrics
                {where_src}
                ORDER BY total_jobs DESC
                LIMIT 25
                """,
                params,
            ).fetchall()

        return {
            "source": src_filter or "all",
            "bronze": {
                "total": bronze_total,
                "by_processing_status": bronze_by_status,
            },
            "silver": {
                "total": silver_total,
                "with_bronze_lineage": silver_with_lineage,
            },
            "gold": {
                "thread_ready_jobs": gold_thread_ready,
                "quality_funnel": [
                    {
                        "source": r["source"],
                        "bronze_total": int(r["bronze_total"]),
                        "accepted": int(r["accepted"]),
                        "duplicate_id": int(r["duplicate_id"]),
                        "duplicate_cross_source": int(r["duplicate_cross_source"]),
                        "out_of_window": int(r["out_of_window"]),
                        "wrong_level": int(r["wrong_level"]),
                        "non_tech": int(r["non_tech"]),
                        "yield_rate_pct": float(r["yield_rate_pct"] or 0.0),
                    }
                    for r in funnel_rows
                ],
                "market_metrics": [
                    {
                        "source": r["source"],
                        "level": r["level"],
                        "work_mode": r["work_mode"],
                        "region_key": r["region_key"],
                        "total_jobs": int(r["total_jobs"]),
                        "curated_jobs": int(r["curated_jobs"]),
                    }
                    for r in market_rows
                ],
            },
        }

    # ---------- Helpers ----------

    @staticmethod
    def _parse_dt(val: str | None) -> datetime | None:
        return datetime.fromisoformat(val) if val else None

    def _row_to_run(self, row: sqlite3.Row) -> ScanRun:
        return ScanRun(
            id=int(row["id"]),
            started_at=datetime.fromisoformat(row["started_at"]),
            finished_at=self._parse_dt(row["finished_at"]),
            window_start=datetime.fromisoformat(row["window_start"]),
            window_end=datetime.fromisoformat(row["window_end"]),
            window_mode=row["window_mode"],
            window_label=row["window_label"],
            is_official=bool(row["is_official"]),
            sources=json.loads(row["sources"]),
            status=row["status"],
            total_fetched=int(row["total_fetched"]),
            total_new=int(row["total_new"]),
            total_duplicates=int(row["total_duplicates"]),
            total_filtered_out=int(row["total_filtered_out"]),
            error_message=row["error_message"],
        )

    def _row_to_job(self, row: sqlite3.Row) -> Job:
        return Job(
            id=int(row["id"]),
            source=row["source"],
            external_id=row["external_id"],
            title=row["title"],
            company=row["company"],
            location=row["location"],
            state_uf=row["state_uf"] if "state_uf" in row.keys() else "",
            work_mode=WorkMode(row["work_mode"]),
            level=JobLevel(row["level"]),
            tech_tags=json.loads(row["tech_tags"]),
            url=row["url"],
            apply_url=row["apply_url"],
            published_at=self._parse_dt(row["published_at"]),
            published_precision=PublishedPrecision(row["published_precision"]),
            published_raw=row["published_raw"],
            description_snippet=row["description_snippet"],
            tweet_text=row["tweet_text"],
            status=JobStatus(row["status"]),
            bronze_job_id=row["bronze_job_id"] if "bronze_job_id" in row.keys() else None,
            first_seen_run_id=row["first_seen_run_id"],
            first_seen_at=self._parse_dt(row["first_seen_at"]),
            updated_at=self._parse_dt(row["updated_at"]),
        )
