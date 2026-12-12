"""U1 tests that need no database: Steps 2.3, 4.8 (P9, certificate), 5.5 (P2, P8), 6.3 (P1)."""

import hashlib
import ipaddress
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import get_args
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st

from coursefit_contracts import TOOL_INPUTS, Goal, Plan
from coursefit_contracts.testing import strategies as cs
from coursefit_platform import MODEL_BACKED_TOOLS, ToolName
from coursefit_platform.access import keys, throttle
from coursefit_platform.access.rate_limit import BUCKETS, buckets_for, simulate, window_start
from coursefit_platform.db.database import RDS_CA_BUNDLE, RDS_CA_BUNDLE_SHA256
from coursefit_platform.db.secrets import DbCredentials, SecretStr
from coursefit_platform.db.timeouts import (
    PLAN_CLEANUP_TIMEOUTS,
    REQUEST_TIMEOUTS,
    JobTimeouts,
    request_startup_options,
)
from coursefit_platform.errors import StoredPlanInvalid
from coursefit_platform.plans.rows import from_row, to_row
from coursefit_platform.settings import PlatformSettings, SettingsError


# ------------------------------------------------------------------ Step 2
def test_tool_names_match_u0_tool_inputs() -> None:
    assert set(get_args(ToolName)) == set(TOOL_INPUTS)
    assert MODEL_BACKED_TOOLS <= set(TOOL_INPUTS)


def test_settings_from_env() -> None:
    env = {"COURSEFIT_DB_SECRET_ARN": "arn:app", "AWS_REGION": "us-east-1"}
    assert PlatformSettings.from_env(env=env) == PlatformSettings("arn:app", "us-east-1")
    migrator = PlatformSettings.from_env(
        migrator=True, env={"COURSEFIT_MIGRATOR_SECRET_ARN": "arn:mig"}
    )
    assert migrator == PlatformSettings("arn:mig", None, migrator=True)


def test_missing_setting_names_the_variable_only() -> None:
    with pytest.raises(SettingsError, match="COURSEFIT_DB_SECRET_ARN"):
        PlatformSettings.from_env(env={"COURSEFIT_MIGRATOR_SECRET_ARN": "arn:secret-value"})


# ------------------------------------------------------------------ Step 4 (pure)
def test_rds_certificate_bundle_hash() -> None:
    """Question 2: any change to the committed bundle is a reviewed diff."""
    assert hashlib.sha256(RDS_CA_BUNDLE.read_bytes()).hexdigest() == RDS_CA_BUNDLE_SHA256


def test_password_is_masked() -> None:
    creds = DbCredentials.from_secret_string(
        '{"host": "h", "port": 5432, "dbname": "d", "username": "u", "password": "hunter2-pw"}'
    )
    assert "hunter2-pw" not in repr(creds) and "hunter2-pw" not in str(creds.password)
    assert creds.password.get_secret_value() == "hunter2-pw"


def test_secret_missing_key_does_not_echo_the_secret() -> None:
    with pytest.raises(ValueError) as caught:
        DbCredentials.from_secret_string('{"host": "h", "password": "hunter2-pw"}')
    assert "hunter2-pw" not in str(caught.value)


def test_request_startup_options() -> None:
    assert request_startup_options() == (
        "-c statement_timeout=2000ms -c lock_timeout=1000ms "
        "-c idle_in_transaction_session_timeout=5000ms"
    )
    assert PLAN_CLEANUP_TIMEOUTS.statement == timedelta(seconds=30)


_durations = st.integers(-5_000, 120_000).map(lambda ms: timedelta(milliseconds=ms))


@given(statement=_durations, lock=_durations, idle=_durations, deadline=_durations)
def test_p9_job_timeouts(
    statement: timedelta, lock: timedelta, idle: timedelta, deadline: timedelta
) -> None:
    """P9: accepted exactly when every value is positive and statement, idle < deadline."""
    positive = all(v >= timedelta(milliseconds=1) for v in (statement, lock, idle))
    accepted = positive and statement < deadline and idle < deadline
    try:
        JobTimeouts(statement, lock, idle).check_deadline(deadline)
    except ValueError:
        assert not accepted
    else:
        assert accepted


def test_request_timeouts_are_the_t2_values() -> None:
    assert REQUEST_TIMEOUTS.as_settings() == (
        ("statement_timeout", "2000ms"),
        ("lock_timeout", "1000ms"),
        ("idle_in_transaction_session_timeout", "5000ms"),
    )


# ------------------------------------------------------------------ Step 5 (pure)
@given(st.integers(0, 50))
def test_generated_keys_are_well_formed(_: int) -> None:
    key = keys.generate_key()
    assert keys.is_well_formed(key)
    assert len(keys.hash_key(key)) == 32


@pytest.mark.parametrize(
    "token", [None, "", "cfk_", "cfk_short", "xyz_" + "a" * 43, "cfk_" + "a" * 42 + "!"]
)
def test_malformed_keys(token: str | None) -> None:
    assert not keys.is_well_formed(token)


@pytest.mark.parametrize("label", ["", "   ", "x" * 65, "tab\there", "nul\x00"])
def test_bad_labels(label: str) -> None:
    with pytest.raises(ValueError):
        keys.clean_label(label)


def test_issued_key_is_masked() -> None:
    issued = keys.IssuedKey(
        client_id=uuid4(),
        api_key=SecretStr("cfk_" + "b" * 43),
        label="lab",
        created_at=datetime.now(UTC),
    )
    assert "b" * 43 not in repr(issued)


_ipv6 = st.integers(0, 2**128 - 1).map(ipaddress.IPv6Address)


@given(prefix=st.integers(0, 2**64 - 1), a=st.integers(0, 2**64 - 1), b=st.integers(0, 2**64 - 1))
def test_p8_same_ipv6_64_same_key(prefix: int, a: int, b: int) -> None:
    first = ipaddress.IPv6Address((prefix << 64) | a)
    second = ipaddress.IPv6Address((prefix << 64) | b)
    if first.ipv4_mapped is not None or second.ipv4_mapped is not None:
        return
    assert throttle.address_key(str(first)) == throttle.address_key(str(second))


@given(st.integers(0, 2**32 - 1), st.integers(0, 2**32 - 1))
def test_p8_different_ipv4_different_keys(a: int, b: int) -> None:
    first, second = str(ipaddress.IPv4Address(a)), str(ipaddress.IPv4Address(b))
    assert (throttle.address_key(first) == throttle.address_key(second)) == (a == b)


def test_ipv4_mapped_counts_as_ipv4() -> None:
    assert throttle.address_key("::ffff:203.0.113.9") == throttle.address_key("203.0.113.9")


@pytest.mark.parametrize("value", [None, "", "not-an-ip", "999.1.1.1"])
def test_unusable_address_has_no_key(value: str | None) -> None:
    assert throttle.address_key(value) is None


_tools = st.sampled_from(sorted(TOOL_INPUTS))
_times = st.datetimes(
    min_value=datetime(2026, 12, 1), max_value=datetime(2026, 12, 3), timezones=st.just(UTC)
)


@given(st.lists(st.tuples(_times, _tools), max_size=400).map(lambda c: sorted(c)))
def test_p2_accepted_calls_never_exceed_limits(calls: list[tuple[datetime, str]]) -> None:
    """P2 (pure): per bucket and window, accepted calls <= limit; refused calls count nothing."""
    decisions = simulate(calls)
    for bucket in BUCKETS:
        per_window: dict[datetime, int] = {}
        for (at, tool), accepted in zip(calls, decisions, strict=True):
            if accepted and bucket in buckets_for(tool):
                key = window_start(at, bucket)
                per_window[key] = per_window.get(key, 0) + 1
        assert all(n <= bucket.limit for n in per_window.values())
    # A refused call changes nothing: dropping it leaves every later decision the same.
    for index, accepted in enumerate(decisions):
        if not accepted:
            rest = calls[:index] + calls[index + 1 :]
            assert simulate(rest) == decisions[:index] + decisions[index + 1 :]
            break


@given(st.datetimes(timezones=st.just(UTC)))
def test_windows_are_utc_aligned(at: datetime) -> None:
    assert window_start(at, BUCKETS[0]).second == 0
    assert window_start(at, BUCKETS[2]).hour == 0


def test_unknown_tool_has_no_buckets() -> None:
    with pytest.raises(ValueError):
        buckets_for("drop_tables")


# ------------------------------------------------------------------ Step 6 (pure)
@given(cs.plans())
def test_p1_plan_row_round_trip(plan: Plan) -> None:
    row = to_row(plan)
    assert from_row(row) == plan
    assert row.selection_count == len(plan.selections)
    assert row.requirement_id == plan.goal.requirement_id


@given(cs.plans())
def test_stored_plan_with_unknown_state_key_fails_closed(plan: Plan) -> None:
    row = to_row(plan)
    bad = row.__class__(**{**row.__dict__, "state": row.state[:-1] + ',"extra":1}'})
    with pytest.raises(StoredPlanInvalid):
        from_row(bad)


@pytest.mark.parametrize("state", ["not json", "[]", '{"goal": {"target_credits": "x"}}'])
def test_invalid_stored_state_fails_closed(state: str) -> None:
    now = datetime.now(UTC)
    row = to_row(
        Plan(
            id=uuid4(),
            client_id=uuid4(),
            version=1,
            goal=Goal(target_credits=Decimal("15")),
            created_at=now,
            last_activity=now,
        )
    )
    with pytest.raises(StoredPlanInvalid):
        from_row(row.__class__(**{**row.__dict__, "state": state}))
