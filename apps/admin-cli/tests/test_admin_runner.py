"""Step 2: the run flow, exit codes and safe error output (FD §6, §7; BR-U7-ER-1 to ER-4)."""

import argparse
import io

import pytest
from u7_support import run_cli

from coursefit_admin.errors import ERROR_EXITS, AdminError, Exit
from coursefit_admin.output import Output
from coursefit_admin.runner import Context, run

MARKER = "MARKER-7f3c-secret-value"


def _ctx() -> tuple[Context, io.StringIO, io.StringIO]:
    out, err = io.StringIO(), io.StringIO()
    return Context(out=Output(out, err), env={}), out, err


def test_every_error_code_has_a_documented_exit() -> None:
    assert set(ERROR_EXITS.values()) <= set(Exit)
    assert ERROR_EXITS["usage"] is Exit.USAGE
    assert ERROR_EXITS["not_configured"] is Exit.CONFIG
    assert ERROR_EXITS["not_found"] is Exit.FAILED
    assert ERROR_EXITS["already_running"] is Exit.ALREADY_RUNNING


def test_unknown_error_code_is_a_programming_error() -> None:
    with pytest.raises(ValueError):
        AdminError("no_such_code")


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["keys"],
        ["keys", "issue"],
        ["keys", "revoke", "--client", "not-a-uuid"],
        ["catalog", "scrape", "--program", "law-jd", "--html", "x.html"],
        ["roster", "inspect-fields", "--term", "FA26"],
        ["roster", "inspect-fields", "--term", "SP27", "--subject", "info"],
        ["roster", "snapshot", "--term", "SP27", "--deadline-minutes", "1"],
        ["roster", "snapshot", "--term", "SP27", "--deadline-minutes", "16"],
    ],
)
def test_usage_errors_exit_2_with_one_line(argv: list[str]) -> None:
    result = run_cli(argv)
    assert result.code == Exit.USAGE
    assert result.stdout == ""
    assert len(result.stderr_lines) == 1
    assert result.stderr.startswith("error: usage: ")


def test_usage_errors_do_not_echo_the_typed_value() -> None:
    result = run_cli(["keys", "revoke", "--client", MARKER])
    assert result.code == Exit.USAGE
    assert MARKER not in result.stderr
    result = run_cli(["catalog", "scrape", "--program", MARKER, "--html", "x"])
    assert MARKER not in result.stderr
    result = run_cli(["keys", "list", MARKER, "extra"])
    assert MARKER not in result.stderr


def test_help_exits_0(capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(["--help"]).code == 0
    assert "keys" in capsys.readouterr().out


def test_admin_error_prints_one_line_and_its_exit() -> None:
    async def command(args: argparse.Namespace, ctx: Context) -> int:
        raise AdminError("not_found", "client 1234")

    ctx, out, err = _ctx()
    assert run(command, argparse.Namespace(), ctx, verbose=False) == Exit.FAILED
    assert out.getvalue() == ""
    assert err.getvalue() == "error: not_found: client 1234\n"


def test_unexpected_exception_is_internal_without_its_text() -> None:
    async def command(args: argparse.Namespace, ctx: Context) -> int:
        raise RuntimeError(MARKER)

    ctx, out, err = _ctx()
    assert run(command, argparse.Namespace(), ctx, verbose=False) == Exit.FAILED
    text = err.getvalue()
    assert "error: internal" in text
    assert MARKER not in text
    assert "Traceback" not in text
    assert '"exception_type":"RuntimeError"' in text  # U1's redacted log line


def test_interrupt_exits_130() -> None:
    async def command(args: argparse.Namespace, ctx: Context) -> int:
        raise KeyboardInterrupt

    ctx, _, err = _ctx()
    assert run(command, argparse.Namespace(), ctx, verbose=False) == Exit.INTERRUPTED
    assert err.getvalue() == "error: interrupted\n"


def test_command_exit_code_is_returned() -> None:
    async def command(args: argparse.Namespace, ctx: Context) -> int:
        ctx.out.result("ok")
        return 0

    ctx, out, err = _ctx()
    assert run(command, argparse.Namespace(), ctx, verbose=False) == 0
    assert out.getvalue() == "ok\n"
    assert err.getvalue() == ""


def test_metrics_never_reach_stdout() -> None:
    """E17: metric lines go nowhere by default, and to stderr with --verbose."""
    from coursefit_platform.observability import emit_metric

    async def command(args: argparse.Namespace, ctx: Context) -> int:
        emit_metric("auth_failure", 1)
        ctx.out.result("result")
        return 0

    for verbose in (False, True):
        ctx, out, err = _ctx()
        try:
            assert run(command, argparse.Namespace(), ctx, verbose=verbose) == 0
        finally:
            from coursefit_platform.observability import configure_metrics

            configure_metrics()
        assert out.getvalue() == "result\n"
        assert ('"_aws"' in err.getvalue()) is verbose
