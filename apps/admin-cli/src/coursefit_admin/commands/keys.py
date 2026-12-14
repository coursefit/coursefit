"""`keys` commands (stubbed in Step 2; implemented in a later Code Generation step)."""

import argparse

from coursefit_admin.runner import Context


async def issue(args: argparse.Namespace, ctx: Context) -> int:
    raise NotImplementedError


async def revoke(args: argparse.Namespace, ctx: Context) -> int:
    raise NotImplementedError


async def list_clients(args: argparse.Namespace, ctx: Context) -> int:
    raise NotImplementedError
