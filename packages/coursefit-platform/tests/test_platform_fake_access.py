"""FakeAccess.list_clients mirrors PostgresAccess (U7 FD Q5)."""

from uuid import uuid4

import pytest

from coursefit_platform.errors import NotFound
from coursefit_platform.testing import FakeAccess


async def test_fake_list_clients_tracks_issue_and_revoke() -> None:
    access = FakeAccess({"fixed-token": uuid4()})
    first = await access.issue_key(" first ")
    second = await access.issue_key("second")
    await access.revoke_key(first.client_id)
    await access.revoke_key(first.client_id)  # idempotent
    clients = await access.list_clients()
    assert [c.client_id for c in clients] == [first.client_id, second.client_id]
    assert clients[0].label == "first"
    assert clients[0].revoked_at is not None and clients[1].revoked_at is None


async def test_fake_revoke_unknown() -> None:
    with pytest.raises(NotFound):
        await FakeAccess().revoke_key(uuid4())
