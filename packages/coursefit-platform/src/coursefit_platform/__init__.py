"""CourseFit U1 Platform: access and identity (C2), plan store (C3), observability (C11),
and the shared database plumbing.

Build one :class:`~coursefit_platform.platform.Platform` per Lambda instance and pass it to
services. Tests use ``Platform.for_tests`` with the doubles in ``coursefit_platform.testing``.

Design: ``aidlc-docs/construction/u1-platform/``.
"""

from coursefit_platform.errors import (
    NotFound,
    PlanLimitReached,
    PlatformError,
    RateLimited,
    StoredPlanInvalid,
    Unauthenticated,
    VersionConflict,
)
from coursefit_platform.platform import Platform
from coursefit_platform.settings import PlatformSettings
from coursefit_platform.tools import MODEL_BACKED_TOOLS, TOOL_NAMES, ToolName

__all__ = [
    "MODEL_BACKED_TOOLS",
    "TOOL_NAMES",
    "NotFound",
    "PlanLimitReached",
    "Platform",
    "PlatformError",
    "PlatformSettings",
    "RateLimited",
    "StoredPlanInvalid",
    "ToolName",
    "Unauthenticated",
    "VersionConflict",
]
