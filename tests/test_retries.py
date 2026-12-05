"""Tests for the retry policy of :class:`WorldBankCommodities`.

No network: ``session.get`` is replaced by a script of answers (real
:class:`requests.Response` objects with a chosen status, or exceptions). Sleeps
are patched out and recorded, and the jitter is pinned to 1.0, so the waits can
be asserted exactly. The disk cache is either off (``cache_dir=""``) or in
``tmp_path``, never the home directory.
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import pytest
import requests

from worldbank_commodities import WorldBankCommodities, core

if TYPE_CHECKING:
    from pathlib import Path

_URL = "https://thedocs.worldbank.org/en/doc/abc/CMO-Historical-Data-Monthly.xlsx"
_BODY = b"workbook bytes"
_PAGE = f'<a href="{_URL}">Monthly prices</a>'

# One scripted answer: an HTTP status, a (status, Retry-After) pair, or an error.
_Step = int | tuple[int, str] | Exception


def _response(status: int, retry_after: str | None = None) -> requests.Response:
    """Build a real response with a status, a body and an optional Retry-After."""
    resp = requests.Response()
    resp.status_code = status
    resp._content = _BODY if status == 200 else f"error {status}".encode()
    resp.url = _URL
    if retry_after is not None:
        resp.headers["Retry-After"] = retry_after
    return resp


class _Script:
    """Answer successive GETs from a script, then ``ok`` once it runs out."""

    def __init__(self, *steps: _Step, ok: bytes = _BODY) -> None:
        """Keep the script and the success body, and count the calls."""
        self.steps = list(steps)
        self.ok = ok
        self.calls = 0

    def __call__(self, *_args: object, **_kwargs: object) -> requests.Response:
        """Play the next step of the script."""
        self.calls += 1
        step = self.steps.pop(0) if self.steps else 200
        if isinstance(step, Exception):
            raise step
        resp = _response(*step) if isinstance(step, tuple) else _response(step)
        if resp.status_code == 200:
            resp._content = self.ok
        return resp


@pytest.fixture
def slept(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record sleeps instead of sleeping; pin the jitter to 1."""
    waits: list[float] = []
    monkeypatch.setattr(time, "sleep", waits.append)
    monkeypatch.setattr(core, "_jitter", lambda: 1.0)
    return waits


def _client(
    monkeypatch: pytest.MonkeyPatch,
    *steps: _Step,
    cache_dir: Path | str = "",
    max_retries: int = core._MAX_RETRIES,
) -> tuple[WorldBankCommodities, _Script]:
    """A client whose session plays ``steps``; the workbook URL is pre-discovered."""
    wb = WorldBankCommodities(cache_dir=cache_dir, max_retries=max_retries)
    wb._url_cache = {"monthly": _URL}
    script = _Script(*steps)
    monkeypatch.setattr(wb.session, "get", script)
    return wb, script


def _fetch(wb: WorldBankCommodities) -> bytes:
    """Download the monthly workbook through the client's choke point."""
    return wb._download_workbook("monthly")


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_transient_status_then_success(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], status: int
) -> None:
    """A transient status is retried with 1s, 2s backoff until it succeeds."""
    wb, script = _client(monkeypatch, status, status)
    assert _fetch(wb) == _BODY
    assert script.calls == 3
    assert slept == [1.0, 2.0]


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_other_4xx_is_not_retried(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], status: int
) -> None:
    """A client error fails at once with the usual HTTPError."""
    wb, script = _client(monkeypatch, status)
    with pytest.raises(requests.HTTPError, match=rf"^{status} Client Error"):
        _fetch(wb)
    assert script.calls == 1
    assert slept == []


def test_exhausted_retries_raise_the_original_error(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """Five 503s in a row: four waits, then the usual HTTPError."""
    wb, script = _client(monkeypatch, 503, 503, 503, 503, 503)
    with pytest.raises(requests.HTTPError, match=r"^503 Server Error") as info:
        _fetch(wb)
    assert info.value.response is not None
    assert info.value.response.status_code == 503
    assert script.calls == 5
    assert slept == [1.0, 2.0, 4.0, 8.0]


@pytest.mark.parametrize(
    ("status", "header", "wait"),
    [
        (429, "7", 7.0),
        (503, "2.5", 2.5),
        (429, "0", 0.0),
        (429, "120", 120.0),  # honoured in full up to 120s
        (503, "45", 45.0),  # above the 30s backoff cap, still honoured
        (429, "Wed, 21 Oct 2026 07:28:00 GMT", 1.0),  # HTTP-date: backoff instead
        (429, "nan", 1.0),
        (500, "7", 1.0),  # only honoured on 429/503
    ],
)
def test_retry_after(
    monkeypatch: pytest.MonkeyPatch,
    slept: list[float],
    status: int,
    header: str,
    wait: float,
) -> None:
    """A numeric Retry-After on 429/503 sets the wait, in full up to 120s."""
    wb, script = _client(monkeypatch, (status, header))
    _fetch(wb)
    assert script.calls == 2
    assert slept == [wait]


def test_max_retries_zero_disables_retries(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """With max_retries=0 the first transient failure is final."""
    wb, script = _client(monkeypatch, 503, max_retries=0)
    with pytest.raises(requests.HTTPError, match="503"):
        _fetch(wb)
    assert script.calls == 1
    assert slept == []


def test_custom_max_retries(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """max_retries sets how many retries follow the first attempt."""
    wb, script = _client(monkeypatch, 503, 503, 503, max_retries=2)
    with pytest.raises(requests.HTTPError, match="503"):
        _fetch(wb)
    assert script.calls == 3
    assert slept == [1.0, 2.0]


def test_negative_max_retries_is_rejected() -> None:
    """A negative retry count is a usage error."""
    with pytest.raises(ValueError, match="max_retries"):
        WorldBankCommodities(cache_dir="", max_retries=-1)


@pytest.mark.parametrize(
    "error",
    [
        requests.ConnectionError("refused"),
        requests.ReadTimeout("timed out"),
        requests.exceptions.ChunkedEncodingError("truncated"),
    ],
)
def test_transport_errors_are_retried(
    monkeypatch: pytest.MonkeyPatch,
    slept: list[float],
    error: Exception,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Connection errors and timeouts are retried and logged."""
    wb, script = _client(monkeypatch, error)
    with caplog.at_level(logging.WARNING, logger="worldbank_commodities"):
        assert _fetch(wb) == _BODY
    assert script.calls == 2
    assert slept == [1.0]
    assert f"(attempt 2/5): {type(error).__name__}" in caplog.text


def test_exhausted_transport_errors_raise_the_original_error(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """The last connection error is raised as is."""
    errors = [requests.ConnectionError(f"refused {n}") for n in range(5)]
    wb, script = _client(monkeypatch, *errors)
    with pytest.raises(requests.ConnectionError, match="refused 4"):
        _fetch(wb)
    assert script.calls == 5
    assert slept == [1.0, 2.0, 4.0, 8.0]


def test_other_request_errors_are_not_retried(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """A malformed request (not a transport hiccup) fails at once."""
    wb, script = _client(monkeypatch, requests.exceptions.InvalidURL("bad url"))
    with pytest.raises(requests.exceptions.InvalidURL, match="bad url"):
        _fetch(wb)
    assert script.calls == 1
    assert slept == []


def test_retry_log_line(
    monkeypatch: pytest.MonkeyPatch,
    slept: list[float],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Each retry is one WARNING on the package logger naming the URL."""
    wb, _ = _client(monkeypatch, 503, 429)
    with caplog.at_level(logging.WARNING, logger="worldbank_commodities"):
        _fetch(wb)
    retries = [r for r in caplog.records if r.getMessage().startswith("Retrying")]
    assert [r.levelno for r in retries] == [logging.WARNING, logging.WARNING]
    assert {r.name for r in retries} == {"worldbank_commodities"}
    assert retries[0].getMessage() == (
        f"Retrying GET {_URL} in 1.0s (attempt 2/5): HTTP 503"
    )
    assert retries[1].getMessage() == (
        f"Retrying GET {_URL} in 2.0s (attempt 3/5): HTTP 429"
    )


def test_landing_page_scrape_is_retried(
    monkeypatch: pytest.MonkeyPatch, slept: list[float]
) -> None:
    """URL discovery goes through the same retries as the download."""
    wb = WorldBankCommodities(cache_dir="")
    script = _Script(502, requests.ConnectionError("reset"), ok=_PAGE.encode())
    monkeypatch.setattr(wb.session, "get", script)
    assert wb.discover_urls() == {"monthly": _URL}
    assert script.calls == 3
    assert slept == [1.0, 2.0]


def test_only_the_successful_answer_is_cached(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], tmp_path: Path
) -> None:
    """Failed attempts write nothing; the eventual success is cached and reused."""
    wb, script = _client(monkeypatch, 503, cache_dir=tmp_path)
    assert _fetch(wb) == _BODY
    assert (tmp_path / "CMO-monthly.xlsx").read_bytes() == _BODY
    assert _fetch(wb) == _BODY  # served from the cache
    assert script.calls == 2


def test_exhausted_retries_cache_nothing(
    monkeypatch: pytest.MonkeyPatch, slept: list[float], tmp_path: Path
) -> None:
    """A download that never succeeds leaves the cache empty."""
    wb, _ = _client(monkeypatch, 503, 503, cache_dir=tmp_path, max_retries=1)
    with pytest.raises(requests.HTTPError):
        _fetch(wb)
    assert list(tmp_path.iterdir()) == []


def test_retry_wait_backoff_and_jitter() -> None:
    """Unpatched: about 1, 2, 4, 8s (within the jitter), capped at 30s."""
    for attempt, base in enumerate([1.0, 2.0, 4.0, 8.0, 16.0], start=1):
        wait = core._retry_wait(attempt, None, None)
        assert 0.8 * base <= wait <= 1.2 * base
    assert core._retry_wait(10, 503, None) == pytest.approx(30.0)
    assert core._retry_wait(1, 503, " 3 ") == pytest.approx(3.0)
    assert core._retry_wait(1, 429, "300") == pytest.approx(120.0)
