"""``SdkLogBridge``: the ``mcp`` SDK's own log records, redacted (NFR Design P5).

Records at WARNING or above become a fixed ``sdk_log`` event with the logger name only:
no message text, arguments, exception text or frames. Lower records are dropped, and the
``mcp`` logger stops propagating, so nothing unfiltered reaches the output.
"""

import logging
import re
from typing import Final

from coursefit_platform.observability.logs import get_logger

_SDK_LOGGER: Final = re.compile(r"^mcp(\.[a-z_]+)*$")
_log = get_logger("coursefit.server")


class SdkLogBridge(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            name = record.name if _SDK_LOGGER.fullmatch(record.name) else "mcp"
            if record.levelno >= logging.ERROR:
                _log.error("sdk_log", sdk_logger=name)
            else:
                _log.warning("sdk_log", sdk_logger=name)
        except Exception:  # noqa: S110 - never fail a request because of logging (U1-NFR-A4)
            pass


def install_sdk_log_bridge() -> None:
    """Idempotent."""
    logger = logging.getLogger("mcp")
    if not any(isinstance(h, SdkLogBridge) for h in logger.handlers):
        logger.addHandler(SdkLogBridge())
    logger.setLevel(logging.WARNING)
    logger.propagate = False
