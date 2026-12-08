from __future__ import annotations

from . import inhire, jobs, scan, sources, system

ALL_ROUTERS = (
    system.router,
    sources.router,
    scan.router,
    jobs.router,
    inhire.router,
)

__all__ = ["ALL_ROUTERS", "inhire", "jobs", "scan", "sources", "system"]
