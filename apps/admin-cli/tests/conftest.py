"""U7 test setup. The fixtures live in ``u7_db.py`` (type-checked); this file only registers
them and marks database tests ``db``. Excluded from mypy because U1 and C5 also have a
``conftest`` module."""

from typing import Any

import pytest
from u7_db import admin_db, admin_db_env, admin_pg, local_env

__all__ = ["admin_db", "admin_db_env", "admin_pg", "local_env"]


def pytest_collection_modifyitems(items: list[Any]) -> None:
    for item in items:
        if "admin_db_env" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.db)
