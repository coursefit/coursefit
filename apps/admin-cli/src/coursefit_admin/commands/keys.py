"""``keys issue``, ``keys revoke`` and ``keys list`` (US-7.1; BR-U7-KEY-1 to KEY-6).

Each command has two halves:
- a **core** over U1's ``Access`` (``issue_key``, ``revoke_key``, ``list_clients``), which the
  admin Lambda reuses unchanged in AWS mode (Step 11);
- a **printer**, which is the same in both modes, so output never depends on the mode.
"""

import argparse
from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from coursefit_admin.config import local_mode
from coursefit_admin.errors import AdminError
from coursefit_admin.output import Output
from coursefit_admin.runner import Context
from coursefit_platform.access.keys import ClientInfo, IssuedKey, clean_label
from coursefit_platform.access.service import Access
from coursefit_platform.errors import NotFound

SHOWN_ONCE = "This key is shown once. Store it now; it can't be shown again."
LIST_HEADER = "client_id\tlabel\tcreated_at\trevoked_at"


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


# ------------------------------------------------------------------ commands (local mode)
async def issue(args: argparse.Namespace, ctx: Context) -> int:
    label = checked_label(args.label)
    mode = local_mode(ctx.env)
    async with ctx.deps.open_access(mode) as access:
        issued = await issue_core(access, label)
    print_issued(ctx.out, issued)
    return 0


async def revoke(args: argparse.Namespace, ctx: Context) -> int:
    mode = local_mode(ctx.env)
    async with ctx.deps.open_access(mode) as access:
        await revoke_core(access, args.client)
    print_revoked(ctx.out, args.client)
    return 0


async def list_clients(args: argparse.Namespace, ctx: Context) -> int:
    mode = local_mode(ctx.env)
    async with ctx.deps.open_access(mode) as access:
        clients = await list_core(access)
    print_clients(ctx.out, clients)
    return 0
