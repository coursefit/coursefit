"""Observability tests (Steps 3.4 and 9.3): P3, P4, library logs, EMF-only stdout, redaction."""

import json
import logging
from datetime import time
from typing import Any
from uuid import uuid4

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError
from u1_support import captured_logs

from coursefit_contracts import ErrorCode, Goal, SayInput, SetBusyBlocksInput, ToolError
from coursefit_platform.access.keys import generate_key
from coursefit_platform.errors import (
    NotFound,
    PlanLimitReached,
    RateLimited,
    StoredPlanInvalid,
    Unauthenticated,
    VersionConflict,
)
from coursefit_platform.observability import errors as boundary
from coursefit_platform.observability.errors import (
    DEFAULT_MESSAGES,
    error_boundary,
    register_error,
    to_tool_error,
)
from coursefit_platform.observability.logs import (
    FIELD_VALIDATORS,
    get_logger,
    request_context,
)
from coursefit_platform.observability.metrics import emit_metric

FIXED_KEYS = {
    "timestamp",
    "level",
    "component",
    "event",
    "exception_type",
    "exception_frames",
    "dropped_fields",
}

# Values start with "!", which no allow-listed field accepts, so each must be dropped.
_secret_values = st.text(min_size=6, max_size=40).map(lambda s: "!" + s)
_names = st.sampled_from(sorted(FIELD_VALIDATORS)) | st.text(min_size=1, max_size=20)


def _assert_absent(secret: str, text: str) -> None:
    assert secret not in text
    assert json.dumps(secret)[1:-1] not in text


# ------------------------------------------------------------------ P3
@settings(max_examples=200)
@given(st.dictionaries(_names.filter(lambda n: n != "event"), _secret_values, max_size=8))
def test_p3_log_filter_drops_everything_not_allow_listed(fields: dict[str, str]) -> None:
    with captured_logs() as logs:
        get_logger("coursefit.test").info("p3_event", **fields)
    [line] = logs.lines
    for name, value in line.items():
        if name in FIXED_KEYS:
            continue
        check = FIELD_VALIDATORS[name]  # KeyError means a non-allow-listed field got through
        assert check(value) is not None
    for value in fields.values():
        _assert_absent(value, logs.text)
    if fields:
        assert line["dropped_fields"]


@given(
    tool=st.sampled_from(["say", "get_plan"]),
    client=st.uuids(),
    count=st.integers(0, 10_000),
)
def test_p3_valid_fields_pass(tool: str, client: Any, count: int) -> None:
    with captured_logs() as logs:
        get_logger("coursefit.test").info(
            "ok_event", tool=tool, client_id=client, result_count=count
        )
    [line] = logs.lines
    assert line["tool"] == tool and line["client_id"] == str(client)
    assert line["result_count"] == count and "dropped_fields" not in line


def test_wrong_types_are_dropped() -> None:
    with captured_logs() as logs:
        get_logger("coursefit.test").info(
            "typed", result_count="12", used_fallback="yes", latency_ms=float("nan")
        )
    [line] = logs.lines
    assert line["dropped_fields"] == ["latency_ms", "result_count", "used_fallback"]


def test_catalog_fields_pass_when_valid() -> None:
    """U2 C4 startup event fields (C4-NFR-O1) are allow-listed and keep their values."""
    digest = "sha256:" + "0123456789abcdef" * 4
    with captured_logs() as logs:
        get_logger("coursefit.catalog").info(
            "catalog_rules_loaded",
            verified_count=5,
            unverified_count=27,
            removed_count=0,
            rules_sha256=digest,
        )
    [line] = logs.lines
    assert line["verified_count"] == 5 and line["unverified_count"] == 27
    assert line["removed_count"] == 0 and line["rules_sha256"] == digest
    assert "dropped_fields" not in line


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("verified_count", -1),
        ("unverified_count", True),
        ("removed_count", "3"),
        ("rules_sha256", "0123456789abcdef" * 4),  # no prefix
        ("rules_sha256", "sha256:" + "0123456789ABCDEF" * 4),  # uppercase hex
        ("rules_sha256", "sha256:" + "0" * 63),  # too short
        ("rules_sha256", "sha256:" + "0" * 64 + " leaked text"),
    ],
)
def test_catalog_fields_dropped_when_invalid(field: str, value: object) -> None:
    with captured_logs() as logs:
        get_logger("coursefit.catalog").info("catalog_rules_loaded", **{field: value})
    [line] = logs.lines
    assert field not in line
    assert line["dropped_fields"] == [field]


# ------------------------------------------------------------------ library logs, exceptions
def test_third_party_messages_and_arguments_never_logged() -> None:
    with captured_logs() as logs:
        logging.getLogger("psycopg").warning("connect failed password=%s", "hunter2-secret")
        logging.getLogger("some.lib").error("token %s", "cfk_leak", extra={"password": "pw-x"})
        logging.getLogger().warning("free text with busy 09:00-10:00")
    assert len(logs.lines) == 3
    assert all(line["event"] == "library_log" for line in logs.lines)
    for secret in ("hunter2-secret", "cfk_leak", "pw-x", "09:00", "connect failed"):
        _assert_absent(secret, logs.text)


def test_exceptions_logged_as_type_and_frames_only() -> None:
    def fail() -> None:
        raise ValueError("student wrote: secret plans")

    with captured_logs() as logs:
        try:
            fail()
        except ValueError as error:
            get_logger("coursefit.test").error("failed", exc=error)
    [line] = logs.lines
    assert line["exception_type"] == "ValueError"
    assert any(
        frame.endswith(":fail:" + frame.rsplit(":", 1)[1]) for frame in line["exception_frames"]
    )
    _assert_absent("secret plans", logs.text)


def test_debug_lines_skipped_at_info() -> None:
    with captured_logs(logging.INFO) as logs:
        get_logger("coursefit.test").debug("noisy")
    assert logs.lines == []


def test_request_context_adds_request_id_and_tool() -> None:
    with captured_logs() as logs:
        with request_context("req-123", "say"):
            get_logger("coursefit.test").info("inside")
        get_logger("coursefit.test").info("outside")
    inside, outside = logs.lines
    assert inside["request_id"] == "req-123" and inside["tool"] == "say"
    assert "request_id" not in outside and "tool" not in outside


# ------------------------------------------------------------------ metrics
def _stdout_lines(out: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in out.splitlines() if line]


def test_metrics_are_emf_and_stdout_has_nothing_else(capsys: pytest.CaptureFixture[str]) -> None:
    with captured_logs() as logs:
        with request_context("req-1", "get_plan"):
            emit_metric("tool_latency_ms", 12.5)
            emit_metric("rate_limited", 1, {"bucket": "all_minute"})
            emit_metric("rate_limited", 1, {"bucket": "!student text"})  # rejected
            emit_metric("not_a_metric", 1)  # rejected
            emit_metric("auth_failure", float("inf"))  # rejected
            get_logger("coursefit.test").info("a_log_line")
    out = capsys.readouterr().out
    lines = _stdout_lines(out)
    assert len(lines) == 2
    assert all("_aws" in line for line in lines)
    assert lines[0]["tool"] == "get_plan" and lines[0]["tool_latency_ms"] == 12.5
    assert lines[1]["bucket"] == "all_minute"
    assert logs.events().count("metric_rejected") == 3
    _assert_absent("!student text", out + logs.text)


# ------------------------------------------------------------------ P4 and error mapping
def _fixed_messages() -> set[str]:
    return set(DEFAULT_MESSAGES.values()) | {
        "You already have 20 plans. End one with end_plan before starting another.",
        "This plan was changed by another request. Please try again.",
    }


_exceptions = st.sampled_from(
    [
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
        Unauthenticated,
        NotFound,
        PlanLimitReached,
        VersionConflict,
        StoredPlanInvalid,
        "rate",
    ]
)


@settings(max_examples=200)
@given(kind=_exceptions, message=_secret_values)
async def test_p4_error_boundary_never_leaks_exception_text(kind: Any, message: str) -> None:
    exc: Exception = RateLimited(message) if kind == "rate" else kind(message)

    @error_boundary
    async def tool() -> str:
        raise exc

    with captured_logs() as logs:
        result = await tool()
    assert isinstance(result, ToolError)
    assert result.message in _fixed_messages()
    _assert_absent(message, result.message + logs.text)


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (Unauthenticated(), ErrorCode.UNAUTHENTICATED),
        (RateLimited("all_minute"), ErrorCode.RATE_LIMITED),
        (NotFound(), ErrorCode.NOT_FOUND),
        (PlanLimitReached(), ErrorCode.INVALID_INPUT),
        (VersionConflict(), ErrorCode.INVALID_INPUT),
        (StoredPlanInvalid(), ErrorCode.INTERNAL),
        (ZeroDivisionError(), ErrorCode.INTERNAL),
    ],
)
def test_error_codes(exc: Exception, code: ErrorCode) -> None:
    assert to_tool_error(exc).code is code


def test_validation_message_has_paths_not_values() -> None:
    with pytest.raises(ValidationError) as caught:
        Goal.model_validate({"target_credits": "!my-secret-input", "extra_field": "!also"})
    error = to_tool_error(caught.value)
    assert error.code is ErrorCode.INVALID_INPUT
    assert "target_credits" in error.message and "extra_field" in error.message
    _assert_absent("!my-secret-input", error.message)
    _assert_absent("!also", error.message)
    assert len(error.message) <= boundary.MAX_MESSAGE_LENGTH


def test_registered_errors_and_bad_messages() -> None:
    class InfeasibleForTest(Exception):
        public_message = "CS 1110 conflicts with your Tuesday block."

    class BrokenMessage(Exception):
        pass

    register_error(InfeasibleForTest, ErrorCode.INFEASIBLE_SELECTION, lambda e: e.public_message)  # type: ignore[attr-defined]
    register_error(BrokenMessage, ErrorCode.MODEL_UNAVAILABLE, lambda e: 1 / 0)  # type: ignore[arg-type,return-value]
    assert to_tool_error(InfeasibleForTest()).message == InfeasibleForTest.public_message
    broken = to_tool_error(BrokenMessage("!x"))
    assert broken.code is ErrorCode.MODEL_UNAVAILABLE
    assert broken.message == DEFAULT_MESSAGES[ErrorCode.MODEL_UNAVAILABLE]


async def test_error_boundary_passes_results_through() -> None:
    @error_boundary
    async def tool(x: int) -> int:
        return x + 1

    assert await tool(1) == 2


# ------------------------------------------------------------------ Step 9.3: redaction
async def test_redaction_of_keys_busy_blocks_and_messages(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Drive set_busy_blocks- and say-shaped requests through the boundary; nothing leaks."""
    key = generate_key()
    busy = SetBusyBlocksInput.model_validate(
        {
            "plan_id": str(uuid4()),
            "weekly": [{"day": "TU", "start": "13:17", "end": "14:43"}],
        }
    )
    say = SayInput(plan_id=uuid4(), message="I secretly work nights at the bakery")
    log = get_logger("coursefit.services")

    @error_boundary
    async def set_busy_blocks(request: SetBusyBlocksInput, token: str) -> None:
        log.info("busy_received", weekly=request.weekly, token=token, weekly_count=1)
        raise RuntimeError(f"cannot save {request.model_dump_json()} for {token}")

    @error_boundary
    async def say_tool(request: SayInput, token: str) -> None:
        log.info("say_received", message=request.message, api_key=token)
        raise ValueError(request.message)

    with captured_logs() as logs:
        with request_context("req-busy", "set_busy_blocks"):
            first = await set_busy_blocks(busy, key)
        with request_context("req-say", "say"):
            second = await say_tool(say, key)
    out = capsys.readouterr().out
    assert isinstance(first, ToolError) and isinstance(second, ToolError)
    # Drop the timestamps, which could contain "13:17" by chance; everything else stays.
    log_text = json.dumps(
        [{k: v for k, v in line.items() if k != "timestamp"} for line in logs.lines]
    )
    everything = log_text + out + first.model_dump_json() + second.model_dump_json()
    for secret in (key, "13:17", "14:43", "bakery", "secretly work"):
        _assert_absent(secret, everything)
    assert busy.weekly[0].start == time(13, 17)
    assert {"busy_received", "say_received", "tool_error"} <= set(logs.events())
    assert any(line.get("weekly_count") == 1 for line in logs.lines)


def test_recommendation_attempt_logs_allow_only_safe_metadata() -> None:
    with captured_logs() as records:
        get_logger("recommend.gateway").info(
            "model_attempt",
            model_task="rank",
            model_outcome="success",
            input_tokens=12,
            output_tokens=5,
            model_id="provider/model",
            used_fallback=False,
            prompt="private text",
        )
    [payload] = records.lines
    assert payload["model_task"] == "rank"
    assert payload["model_outcome"] == "success"
    assert payload["input_tokens"] == 12
    assert payload["output_tokens"] == 5
    assert "private text" not in records.text


# ------------------------------------------------------------------ configure_metrics (U7 FD §5)
def test_configure_metrics_routes_discards_and_restores(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import io

    from coursefit_platform.observability import configure_metrics

    elsewhere = io.StringIO()
    try:
        configure_metrics(elsewhere)
        emit_metric("auth_failure", 1)
        configure_metrics(None)
        emit_metric("auth_failure", 1)
    finally:
        configure_metrics()  # back to the Lambda default: sys.stdout at write time
    emit_metric("auth_failure", 1)
    assert len(_stdout_lines(elsewhere.getvalue())) == 1
    assert len(_stdout_lines(capsys.readouterr().out)) == 1


# ------------------------------------------------------------------ U6 access log (I-U1-1)
def test_u6_http_fields_pass_when_valid() -> None:
    with captured_logs() as logs:
        get_logger("coursefit.server").info(
            "http_request",
            http_method="POST",
            http_path="/mcp",
            http_status=200,
            mcp_method="tools/call",
        )
        get_logger("coursefit.server").warning("sdk_log", sdk_logger="mcp.server.streamable_http")
    first, second = logs.lines
    assert first["http_method"] == "POST" and first["http_path"] == "/mcp"
    assert first["http_status"] == 200 and first["mcp_method"] == "tools/call"
    assert second["sdk_logger"] == "mcp.server.streamable_http"
    assert "dropped_fields" not in first and "dropped_fields" not in second


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("http_method", "PATCH"),
        ("http_path", "/mcp?key=secret"),
        ("http_status", 99),
        ("http_status", 600),
        ("http_status", True),
        ("http_status", "200"),
        ("mcp_method", "tools/secret"),
        ("sdk_logger", "httpx"),
        ("sdk_logger", "mcp.server Bearer abc"),
    ],
)
def test_u6_http_fields_dropped_when_invalid(field: str, value: object) -> None:
    with captured_logs() as logs:
        get_logger("coursefit.server").info("http_request", **{field: value})
    [line] = logs.lines
    assert field not in line
    assert line["dropped_fields"] == [field]
