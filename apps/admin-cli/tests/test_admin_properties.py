"""Step 11, PBT-02: the admin event and response survive the invoke's JSON round trip.

Whatever the CLI sends, the handler parses to the same event; whatever the handler returns,
the CLI parses to the same response, the issued key included (masked everywhere else).
"""

import json
from datetime import UTC, timedelta, timezone

from hypothesis import given
from hypothesis import strategies as st
from pydantic import SecretStr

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
from coursefit_platform.access.keys import KEY_PATTERN, MAX_LABEL_LENGTH

labels = (
    st.text(
        alphabet=st.characters(blacklist_categories=("Cc", "Cs")),
        min_size=1,
        max_size=MAX_LABEL_LENGTH,
    )
    .map(str.strip)
    .filter(lambda text: 1 <= len(text) <= MAX_LABEL_LENGTH)
)
moments = st.datetimes(
    timezones=st.sampled_from([UTC, timezone(timedelta(hours=-5)), timezone(timedelta(hours=9))])
)
keys = st.from_regex(KEY_PATTERN, fullmatch=True)

events = st.one_of(
    st.builds(IssueEvent, command=st.just("keys.issue"), label=labels),
    st.builds(RevokeEvent, command=st.just("keys.revoke"), client_id=st.uuids()),
    st.builds(ListEvent, command=st.just("keys.list")),
)
rows = st.builds(
    ClientRow,
    client_id=st.uuids(),
    label=labels,
    created_at=moments,
    revoked_at=st.none() | moments,
)
results = st.one_of(
    st.builds(
        IssuedResult,
        client_id=st.uuids(),
        label=labels,
        created_at=moments,
        api_key=keys.map(SecretStr),
    ),
    st.builds(RevokedResult, client_id=st.uuids()),
    st.lists(rows, max_size=5),
)
failures = st.builds(
    AdminResponse.failure,
    code=st.sampled_from(["invalid_input", "not_found", "db_unavailable", "internal"]),
    message=st.text(alphabet=st.characters(min_codepoint=0x20, max_codepoint=0x7E), max_size=200),
)
responses = st.one_of(results.map(AdminResponse.success), failures)


@given(events)
def test_event_round_trips(event: IssueEvent | RevokeEvent | ListEvent) -> None:
    wire = json.loads(json.dumps(event.model_dump(mode="json")))
    assert ADMIN_EVENT.validate_python(wire) == event


@given(responses)
def test_response_round_trips_with_the_key_only_in_the_payload(response: AdminResponse) -> None:
    payload = response.payload()
    parsed = AdminResponse.model_validate_json(json.dumps(payload))
    assert parsed == response
    if isinstance(response.result, IssuedResult):
        key = response.result.api_key.get_secret_value()
        assert payload["result"]["api_key"] == key  # type: ignore[index]
        assert key not in repr(parsed)
        assert key not in str(response.model_dump())
