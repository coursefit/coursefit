"""C5 test setup. The fixtures live in ``c5_db.py`` (type-checked); this file only
registers them and marks database tests ``db``. Excluded from mypy because U1 also has a
``conftest`` module."""

from typing import Any

import pytest
from c5_db import roster_db, roster_db_env, roster_pg

__all__ = ["roster_db", "roster_db_env", "roster_pg"]


def pytest_collection_modifyitems(items: list[Any]) -> None:
    for item in items:
        if "roster_db_env" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.db)
