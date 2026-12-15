"""P-U8-7: the API key never appears in reports, logs, output or errors (NFR-U8-S1, S4).

Runs the real ``OpenRouterGateway`` with a known fake key against a mocked endpoint that
echoes the key back in its error body, with every log level on.
"""

import logging
from pathlib import Path

import httpx
import pytest
import respx
from bench_support import RULE_FILE, SHIPPED_SCENARIOS, SHIPPED_SNAPSHOT

from coursefit_bench import cli
from coursefit_platform.observability import configure_logging
from coursefit_recommend.gateway import OPENROUTER_URL

FAKE_KEY = "sk-or-v1-u8-known-fake-key-0123456789abcdef"


@respx.mock
def test_p_u8_7_key_never_leaks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_keys: list[str] = []

    def echo(request: httpx.Request) -> httpx.Response:
        seen_keys.append(request.headers.get("Authorization", ""))
        return httpx.Response(401, json={"error": {"code": 401, "message": f"bad key {FAKE_KEY}"}})

    respx.post(OPENROUTER_URL).mock(side_effect=echo)
    monkeypatch.setenv(cli.KEY_VARIABLE, FAKE_KEY)
    monkeypatch.setattr(cli, "configure_logging", lambda level: configure_logging(logging.DEBUG))
    results = tmp_path / "results"
    code = cli.main(
        [
            "run",
            "--models",
            "m/a,m/b",
            "--snapshot",
            str(SHIPPED_SNAPSHOT),
            "--scenario-dir",
            str(SHIPPED_SCENARIOS),
            "--rules",
            str(RULE_FILE),
            "--results",
            str(results),
        ]
    )
    out = capsys.readouterr()

    assert seen_keys and all(k == f"Bearer {FAKE_KEY}" for k in seen_keys)  # real path used
    assert code == 0  # failed runs are results, not violations
    written = "".join(p.read_text() for p in results.rglob("*") if p.is_file())
    assert "model_unavailable" in written
    assert '"event"' in out.err  # the debug logs really were captured
    assert "I work Fridays after noon" not in out.err  # logs hold no message text (S4)
    assert "I work Fridays after noon" in written  # it belongs in the report only
    for text in (out.out, out.err, written):
        assert FAKE_KEY not in text
        assert FAKE_KEY[-12:] not in text
