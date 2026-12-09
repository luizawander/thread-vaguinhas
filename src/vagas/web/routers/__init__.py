from __future__ import annotations

from . import inhire, jobs, medallion, scan, sources, system

ALL_ROUTERS = (
    system.router,
    sources.router,
    scan.router,
    jobs.router,
    inhire.router,
    medallion.router,
)

__all__ = ["ALL_ROUTERS", "inhire", "jobs", "medallion", "scan", "sources", "system"]
