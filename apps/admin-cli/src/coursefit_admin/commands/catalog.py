"""`catalog` commands (stubbed in Step 2; implemented in a later Code Generation step)."""

import argparse

from coursefit_admin.runner import Context


async def scrape(args: argparse.Namespace, ctx: Context) -> int:
    raise NotImplementedError


async def check(args: argparse.Namespace, ctx: Context) -> int:
    raise NotImplementedError
