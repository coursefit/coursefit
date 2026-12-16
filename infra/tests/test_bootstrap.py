"""Exercise the temporary master-secret adapter without AWS or a database."""

import asyncio
import importlib.util
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

spec = importlib.util.spec_from_file_location(
    "coursefit_bootstrap", Path(__file__).parents[1] / "coursefit_bootstrap.py"
)
assert spec and spec.loader
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


@pytest.fixture
def secrets(monkeypatch):
    host = "db.example.invalid"
    monkeypatch.setenv("COURSEFIT_DB_HOST", host)
    values = {}
    for name, user in [
        ("MASTER", "owner"),
        ("MIGRATOR", "coursefit_migrator"),
        ("DB", "coursefit_app"),
    ]:
        monkeypatch.setenv(f"COURSEFIT_{name}_SECRET_ARN", name)
        values[name] = {"username": user, "password": name}
        if name != "MASTER":
            values[name]["host"] = host
    client = MagicMock()
    client.get_secret_value.side_effect = lambda SecretId: {
        "SecretString": json.dumps(values[SecretId])
    }
    monkeypatch.setattr(adapter.boto3, "client", lambda *args, **kwargs: client)
    monkeypatch.setattr(adapter, "bootstrap", AsyncMock())
    return values


def test_master_uses_verified_host_and_roles(secrets):
    assert adapter.handler({}, None) == {"ok": True}
    db, passwords = adapter.bootstrap.await_args.args
    assert set(passwords) == set(adapter.ROLES)
    assert passwords["coursefit_migrator"].get_secret_value() == "MIGRATOR"
    assert passwords["coursefit_app"].get_secret_value() == "DB"
    assert asyncio.run(db._credentials.get()).host == "db.example.invalid"


def test_wrong_target_fails_before_write(secrets):
    secrets["DB"]["host"] = "other.example.invalid"
    with pytest.raises(RuntimeError, match="^Database bootstrap failed$"):
        adapter.handler({}, None)
    adapter.bootstrap.assert_not_awaited()
