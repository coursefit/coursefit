"""U6 test setup. The fixtures live in ``u6_db.py`` (type-checked); this file only registers
them and marks database tests ``db``. Excluded from mypy because other units also have a
``conftest`` module."""

from typing import Any

import pytest
from u6_db import server_db, server_db_env, server_pg

__all__ = ["server_db", "server_db_env", "server_pg"]


def pytest_collection_modifyitems(items: list[Any]) -> None:
    for item in items:
        if "server_db_env" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.db)
