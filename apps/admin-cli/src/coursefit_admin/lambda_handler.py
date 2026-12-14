"""The admin Lambda: ``keys issue | revoke | list`` inside the VPC (NFR A1 to A5, S1, S3, S4).

U6 bundles this module and points the ``coursefit-admin`` function at ``handler``. It runs
the same command cores as local mode (``commands.keys``) against U1's ``Access`` with the
``coursefit_app`` role, so the two modes can't drift apart.

- The ``Platform`` and the event loop are built once per Lambda instance, on the first
  invocation (the cold start). Building them at import would make importing this module
  read the environment, which tests and the CLI must be able to avoid.
- ``begin_invocation()`` runs first in every invocation (U1 T-3).
- The event and the response are **never logged** (NFR S1): the response carries the new
  key. Only U1's ``key_issued`` event (client ID only) and errors are logged.
- Every failure is an ``AdminResponse`` with a code from FD §7 and a safe message. An
  unexpected exception is ``internal``, logged with U1's exception type and frames only.
"""

import asyncio
import functools

import psycopg
from pydantic import ValidationError

from coursefit_admin.commands.keys import issue_core, list_core, revoke_core
from coursefit_admin.errors import AdminError
from coursefit_admin.events import (
    ADMIN_EVENT,
    AdminResponse,
    ClientRow,
    IssuedResult,
    IssueEvent,
    ListEvent,
    RevokedResult,
    RevokeEvent,
)
from coursefit_platform.observability import configure_logging, get_logger
from coursefit_platform.platform import Platform
from coursefit_platform.settings import PlatformSettings

_log = get_logger("coursefit.admin.lambda")

INVALID_EVENT = "the admin event is not valid"


class AdminRuntime:
    """One per Lambda instance: the platform and the one event loop it runs on."""

    def __init__(self, platform: Platform, loop: asyncio.AbstractEventLoop | None = None) -> None:
        self._platform = platform
        self._loop = loop or asyncio.new_event_loop()

    def handle(self, event: object) -> dict[str, object]:
        try:
            admin_event = ADMIN_EVENT.validate_python(event)
        except ValidationError:
            # Checked before any database work (NFR S3). The message never echoes the input.
            return AdminResponse.failure("invalid_input", INVALID_EVENT).payload()
        response = self._loop.run_until_complete(self._dispatch(admin_event))
        return response.payload()

    async def _dispatch(self, event: IssueEvent | RevokeEvent | ListEvent) -> AdminResponse:
        try:
            await self._platform.begin_invocation()
            access = self._platform.access
            match event:
                case IssueEvent(label=label):
                    return AdminResponse.success(
                        IssuedResult.from_issued(await issue_core(access, label))
                    )
                case RevokeEvent(client_id=client_id):
                    await revoke_core(access, client_id)
                    return AdminResponse.success(RevokedResult(client_id=client_id))
                case ListEvent():
                    clients = await list_core(access)
                    return AdminResponse.success([ClientRow.from_info(c) for c in clients])
        except AdminError as error:
            return AdminResponse.failure(error.code, error.message)
        except (psycopg.OperationalError, OSError):
            _log.warning("admin_db_unavailable")
            return AdminResponse.failure("db_unavailable")
        except Exception as exc:
            _log.error("admin_internal_error", exc=exc)
            return AdminResponse.failure("internal")


@functools.cache
def _runtime() -> AdminRuntime:
    """The cold start: logging once, then the platform for ``COURSEFIT_DB_SECRET_ARN``."""
    configure_logging()
    return AdminRuntime(Platform.create(PlatformSettings.from_env()))


def handler(event: object, context: object) -> dict[str, object]:
    """The ``coursefit-admin`` Lambda entry point: ``AdminEvent`` in, ``AdminResponse`` out."""
    return _runtime().handle(event)
