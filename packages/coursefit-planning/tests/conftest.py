"""U5 test setup. The fixtures live in ``u5_db.py`` (type-checked); this file only registers
them and marks database tests ``db``. Excluded from mypy because U1, C5 and U7 also have a
``conftest`` module."""

from typing import Any

import pytest
from u5_db import planning_db, planning_db_env, planning_pg

__all__ = ["planning_db", "planning_db_env", "planning_pg"]


def pytest_collection_modifyitems(items: list[Any]) -> None:
    for item in items:
        if "planning_db_env" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.db)
