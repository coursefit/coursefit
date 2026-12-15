"""``keys issue``, ``keys revoke`` and ``keys list`` (US-7.1; BR-U7-KEY-1 to KEY-6).

Each command has two halves:
- a **core** over U1's ``Access`` (``issue_key``, ``revoke_key``, ``list_clients``). Local mode
  runs it in process; in AWS mode the admin Lambda runs the same core (``lambda_handler``);
- a **printer**, which is the same in both modes, so output never depends on the mode
  (BR-U7-CF-6).
"""

import argparse
import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from coursefit_admin.config import AwsMode, run_mode
from coursefit_admin.errors import ERROR_EXITS, AdminError
from coursefit_admin.events import (
    ISSUE,
    LIST,
    REVOKE,
    AdminResponse,
    ClientRow,
    IssuedResult,
    IssueEvent,
    ListEvent,
    RevokedResult,
    RevokeEvent,
)
from coursefit_admin.output import Output
from coursefit_admin.runner import Context
from coursefit_platform.access.keys import ClientInfo, IssuedKey, clean_label
from coursefit_platform.access.service import Access
from coursefit_platform.errors import NotFound

SHOWN_ONCE = "This key is shown once. Store it now; it can't be shown again."
LIST_HEADER = "client_id\tlabel\tcreated_at\trevoked_at"
# NFR R2: an AWS-mode issue that may have run without the key reaching the operator.
MAY_HAVE_BEEN_CREATED = (
    "the key may have been created but was not received; "
    "run `keys list` and revoke any unknown client"
)


def utc(moment: datetime) -> str:
    """UTC, ISO 8601, to the second (BR-U7-OUT-3)."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def checked_label(label: str) -> str:
    """BR-U7-KEY-3: checked before any connection, so a bad label writes nothing."""
    try:
        return clean_label(label)
    except ValueError:
        raise AdminError(
            "invalid_label", "--label must be 1 to 64 characters with no control characters"
        ) from None


# ------------------------------------------------------------------ core (shared with the Lambda)
async def issue_core(access: Access, label: str) -> IssuedKey:
    return await access.issue_key(checked_label(label))


async def revoke_core(access: Access, client_id: UUID) -> None:
    try:
        await access.revoke_key(client_id)
    except NotFound:
        raise AdminError("not_found", f"client {client_id}") from None


async def list_core(access: Access) -> list[ClientInfo]:
    return await access.list_clients()


# ------------------------------------------------------------------ printers (both modes)
def print_issued(out: Output, issued: IssuedKey) -> None:
    """BR-U7-KEY-1, KEY-2: the key alone on stdout; everything else on stderr."""
    out.note(f"client_id: {issued.client_id}")
    out.note(f"label: {issued.label}")
    out.note(f"created_at: {utc(issued.created_at)}")
    out.note(SHOWN_ONCE)
    out.result(issued.api_key.get_secret_value())


def print_revoked(out: Output, client_id: UUID) -> None:
    out.result(f"revoked {client_id}")


def print_clients(out: Output, clients: Sequence[ClientInfo]) -> None:
    """BR-U7-KEY-5, OUT-4: oldest first; revoked clients included; never a hash."""
    out.result(LIST_HEADER)
    for client in sorted(clients, key=lambda c: (c.created_at, str(c.client_id))):
        revoked = utc(client.revoked_at) if client.revoked_at is not None else "-"
        out.result(f"{client.client_id}\t{client.label}\t{utc(client.created_at)}\t{revoked}")


# ------------------------------------------------------------------ AWS mode (NFR A1, R1, R2)
def _failed(response: AdminResponse) -> AdminError:
    """The handler's error as the CLI's own; a code this CLI doesn't know is ``internal``."""
    error = response.error
    if error is None or error.code not in ERROR_EXITS:
        return AdminError("internal")
    return AdminError(error.code, error.message)


async def _aws_issue(ctx: Context, mode: AwsMode, label: str) -> IssuedKey:
    transport = ctx.deps.admin_transport(mode.admin())
    try:
        response = await transport.invoke(IssueEvent(command=ISSUE, label=label))
    except AdminError as error:
        if error.code == "admin_unavailable":  # it may have run: never retried (NFR S2)
            raise AdminError("admin_unavailable", MAY_HAVE_BEEN_CREATED) from None
        raise
    except (KeyboardInterrupt, asyncio.CancelledError):
        ctx.out.warn(MAY_HAVE_BEEN_CREATED)  # NFR R3: the request may still complete
        raise
    if not response.ok:
        raise _failed(response)
    if not isinstance(response.result, IssuedResult):
        raise AdminError("admin_unavailable", MAY_HAVE_BEEN_CREATED)
    return response.result.to_issued()


async def _aws_revoke(ctx: Context, mode: AwsMode, client_id: UUID) -> None:
    transport = ctx.deps.admin_transport(mode.admin())
    response = await transport.invoke(RevokeEvent(command=REVOKE, client_id=client_id))
    if not response.ok:
        raise _failed(response)
    if not isinstance(response.result, RevokedResult) or response.result.client_id != client_id:
        raise AdminError("admin_unavailable")


async def _aws_list(ctx: Context, mode: AwsMode) -> list[ClientInfo]:
    transport = ctx.deps.admin_transport(mode.admin())
    response = await transport.invoke(ListEvent(command=LIST))
    if not response.ok:
        raise _failed(response)
    if not isinstance(response.result, list):
        raise AdminError("admin_unavailable")
    return [row.to_info() for row in response.result if isinstance(row, ClientRow)]


# ------------------------------------------------------------------ commands (both modes)
async def issue(args: argparse.Namespace, ctx: Context) -> int:
    label = checked_label(args.label)  # before any connection or invoke (BR-U7-KEY-3)
    mode = run_mode(ctx.env, "admin")
    if isinstance(mode, AwsMode):
        issued = await _aws_issue(ctx, mode, label)
    else:
        async with ctx.deps.open_access(mode) as access:
            issued = await issue_core(access, label)
    print_issued(ctx.out, issued)
    return 0


async def revoke(args: argparse.Namespace, ctx: Context) -> int:
    mode = run_mode(ctx.env, "admin")
    if isinstance(mode, AwsMode):
        await _aws_revoke(ctx, mode, args.client)
    else:
        async with ctx.deps.open_access(mode) as access:
            await revoke_core(access, args.client)
    print_revoked(ctx.out, args.client)
    return 0


async def list_clients(args: argparse.Namespace, ctx: Context) -> int:
    mode = run_mode(ctx.env, "admin")
    if isinstance(mode, AwsMode):
        clients = await _aws_list(ctx, mode)
    else:
        async with ctx.deps.open_access(mode) as access:
            clients = await list_core(access)
    print_clients(ctx.out, clients)
    return 0
