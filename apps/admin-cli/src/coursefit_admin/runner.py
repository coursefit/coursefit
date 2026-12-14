"""The run flow every command shares (FD business-logic-model §0; BR-U7-ER-1 to ER-4).

The runner is the only place that catches exceptions. Command bodies return an exit code
or raise ``AdminError``; anything else becomes ``internal``, with only U1's exception type
and frames logged. No traceback is ever printed.
"""

import argparse
import asyncio
import logging
from collections.abc import Callable, Coroutine, Mapping
from dataclasses import dataclass, field
from typing import Any

from coursefit_admin.errors import AdminError, Exit
from coursefit_admin.output import Output
from coursefit_platform.observability import configure_logging, configure_metrics, get_logger

_log = get_logger("coursefit.admin")


@dataclass
class Context:
    """What a command body may use: output, the environment, and replaceable dependencies."""

    out: Output
    env: Mapping[str, str]
    deps: "Deps" = field(default_factory=lambda: Deps())


@dataclass
class Deps:
    """Factories for outside systems. Production defaults; tests replace them.

    Fields are added by the steps that need them (keys, roster, AWS mode).
    """


Command = Callable[[argparse.Namespace, Context], Coroutine[Any, Any, int]]


def setup_observability(out: Output, *, verbose: bool) -> None:
    """U1 JSON logs on stderr at WARNING, or INFO with ``--verbose`` (Q12).

    Metric lines never reach stdout (BR-U7-OUT-1): discarded, or on stderr with ``--verbose``.
    """
    configure_logging(logging.INFO if verbose else logging.WARNING, out.stderr)
    configure_metrics(out.stderr if verbose else None)


def run(command: Command, args: argparse.Namespace, ctx: Context, *, verbose: bool) -> int:
    setup_observability(ctx.out, verbose=verbose)
    try:
        return int(asyncio.run(command(args, ctx)))
    except AdminError as error:
        ctx.out.error(error)
        return int(error.exit)
    except KeyboardInterrupt:
        ctx.out.error(AdminError("interrupted"))
        return int(Exit.INTERRUPTED)
    except Exception as exc:
        _log.error("admin_internal_error", exc=exc)
        ctx.out.error(AdminError("internal"))
        return int(Exit.FAILED)
