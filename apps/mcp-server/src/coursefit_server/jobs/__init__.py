"""Scheduled and deploy-time job handlers (C12; U6 NFR Design P8).

Entry points (integration handoff):
- ``roster_refresh_handler(event, context)``: ``{"term": "SP27"}`` → numeric counts.
- ``plan_cleanup_handler(event, context)``: ``{}`` → ``{"deleted": n}``.
- ``migrate_handler(event, context)``: ``{}`` → ``{"applied": [versions]}``.

Each runs on the instance's one loop, calls ``begin_invocation()`` (``ensure_ready``) first,
returns counts only, and on failure logs the exception type and re-raises a generic
``RuntimeError("job failed")`` so no data reaches Lambda's error output.
"""

from coursefit_server.jobs.handlers import (
    migrate_handler,
    plan_cleanup_handler,
    roster_refresh_handler,
)

__all__ = ["migrate_handler", "plan_cleanup_handler", "roster_refresh_handler"]
