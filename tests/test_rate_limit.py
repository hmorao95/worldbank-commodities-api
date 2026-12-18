"""
This module tests the request limit of :class:`WorldBankCommodities`.

No network: ``session.get`` is a stub. The throttle's sleeps are recorded by
the autouse ``throttle_waits`` fixture (see ``conftest.py``) and the retry
sleeps by patching ``time.sleep``, so both can be asserted separately. The
clock the throttle reads is frozen so the spacing is exact.
"""

from __future__ import annotations  # For postponed evaluation of annotations

import logging  # For capturing the WARNING log lines
import threading  # For concurrent downloads from several threads
import time  # For freezing the monotonic clock

import pytest  # For fixtures, monkeypatching and expected errors
import requests  # For building real responses

from worldbank_commodities import (
    RATE_LIMIT,  # For the published request limit
    RateLimit,  # For the request limit type
    RateLimitError,  # For the error a faster rate raises
    WorldBankCommodities,  # For the client under test
)
from worldbank_commodities import client as client_module  # For patching module seams

_URL = "https://thedocs.worldbank.org/en/doc/abc/CMO-Historical-Data-Monthly.xlsx"
_ANNUAL = "https://thedocs.worldbank.org/en/doc/abc/CMO-Historical-Data-Annual.xlsx"
_PAGE = f'<a href="{_URL}">m</a> <a href="{_ANNUAL}">a</a>'

# The real seam, kept before the autouse fixture replaces it in each test.
_REAL_THROTTLE_SLEEP = client_module._throttle_sleep


def _response(
    status: int, body: bytes = b"ok", retry_after: str | None = None
) -> requests.Response:
    """This function builds a real response with a status, a body and an optional Retry-After."""
    resp = requests.Response()
    resp.status_code = status
    resp._content = body
    resp.url = _URL
    if retry_after is not None:
        resp.headers["Retry-After"] = retry_after
    return resp


@pytest.fixture
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """This function stops ``time.monotonic`` so no real time passes between requests."""
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)


@pytest.fixture
def retry_sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """This function records retry sleeps instead of sleeping and pins the jitter to 1."""
    waits: list[float] = []
    monkeypatch.setattr(time, "sleep", waits.append)
    monkeypatch.setattr(client_module, "_jitter", lambda: 1.0)
    return waits


def test_rate_limit_constant() -> None:
    """This function checks that the limit is one request per second and that the source says no number is published."""
    assert RATE_LIMIT.requests_per_second == pytest.approx(1.0)
    assert RATE_LIMIT.interval == pytest.approx(1.0)
    assert "no published limit" in RATE_LIMIT.source
    assert "read 2026-12-05" in RATE_LIMIT.source
    assert RATE_LIMIT.describe().startswith("1 request every 1 s (no published")
    assert RateLimit(2.0).describe() == "1 request every 0.5 s"


@pytest.mark.parametrize("rate", [0.0, -1.0, float("nan")])
def test_rate_limit_must_be_positive(rate: float) -> None:
    """This function checks that a RateLimit of zero, a negative or NaN rate is rejected."""
    with pytest.raises(ValueError, match="must be positive"):
        RateLimit(rate)


@pytest.mark.parametrize("rate", [None, 0, 0.0])
def test_default_and_none_use_the_limit(rate: float | None) -> None:
    """This function checks that None or 0 means the limit's own rate: the throttle cannot be disabled."""
    wb = WorldBankCommodities(requests_per_second=rate)
    assert wb._throttle.interval == pytest.approx(RATE_LIMIT.interval)


def test_default_rate_equals_the_limit() -> None:
    """This function checks that the default client spaces requests by exactly the limit's interval."""
    assert WorldBankCommodities()._throttle.interval == pytest.approx(1.0)


def test_slower_rate_is_allowed() -> None:
    """This function checks that a rate below the limit is kept."""
    wb = WorldBankCommodities(requests_per_second=0.25)
    assert wb._throttle.interval == pytest.approx(4.0)


@pytest.mark.parametrize("rate", [1.5, 10.0])
def test_faster_rate_raises(rate: float) -> None:
    """This function checks that asking for more than the limit fails at construction."""
    with pytest.raises(RateLimitError, match="exceeds the provider's limit"):
        WorldBankCommodities(requests_per_second=rate)


def test_negative_rate_raises() -> None:
    """This function checks that a negative rate is a usage error."""
    with pytest.raises(RateLimitError, match="0 or more"):
        WorldBankCommodities(requests_per_second=-1)


def test_rate_limit_error_is_a_value_error() -> None:
    """This function checks that callers catching ValueError keep working."""
    assert issubclass(RateLimitError, ValueError)


def test_page_and_workbooks_wait_per_host(
    monkeypatch: pytest.MonkeyPatch,
    frozen_clock: None,
    throttle_waits: list[float],
) -> None:
    """This function checks that the first request to each host is free; later ones wait the interval."""
    wb = WorldBankCommodities()
    answers = [_response(200, _PAGE.encode()), _response(200), _response(200)]
    monkeypatch.setattr(wb.session, "get", lambda *_a, **_k: answers.pop(0))
    wb._download_workbook("monthly")  # landing page, then first workbook
    assert throttle_waits == []
    wb._download_workbook("annual")  # second workbook on the same host
    assert throttle_waits == [pytest.approx(1.0)]


def test_repeat_downloads_each_wait(
    monkeypatch: pytest.MonkeyPatch,
    frozen_clock: None,
    throttle_waits: list[float],
) -> None:
    """This function checks that nothing is kept on disk: every download is sent and waits its turn."""
    wb = WorldBankCommodities()
    wb._url_cache = {"monthly": _URL}
    calls: list[str] = []

    def get(url: str, **_kwargs: object) -> requests.Response:
        calls.append(url)
        return _response(200)

    monkeypatch.setattr(wb.session, "get", get)
    for _ in range(3):
        wb._download_workbook("monthly")
    assert calls == [_URL] * 3
    assert throttle_waits == [pytest.approx(1.0)] * 2


def test_every_retry_waits_on_the_throttle(
    monkeypatch: pytest.MonkeyPatch,
    frozen_clock: None,
    throttle_waits: list[float],
    retry_sleeps: list[float],
) -> None:
    """This function checks that retries go through the throttle too, after the retry wait."""
    wb = WorldBankCommodities(requests_per_second=0.5)
    wb._url_cache = {"monthly": _URL}
    answers = [_response(503), _response(503), _response(200)]
    monkeypatch.setattr(wb.session, "get", lambda *_a, **_k: answers.pop(0))
    wb._download_workbook("monthly")
    assert retry_sleeps == [1.0, 2.0]
    assert throttle_waits == [pytest.approx(2.0), pytest.approx(2.0)]


def test_clients_share_one_budget_per_host(
    monkeypatch: pytest.MonkeyPatch,
    frozen_clock: None,
    throttle_waits: list[float],
) -> None:
    """This function checks that a second client does not get a fresh allowance for the same host."""
    first = WorldBankCommodities()
    second = WorldBankCommodities()
    for wb in (first, second):
        wb._url_cache = {"monthly": _URL}
        monkeypatch.setattr(wb.session, "get", lambda *_a, **_k: _response(200))
    first._download_workbook("monthly")
    second._download_workbook("monthly")
    assert throttle_waits == [pytest.approx(1.0)]


def test_threads_share_one_budget(
    monkeypatch: pytest.MonkeyPatch, throttle_waits: list[float]
) -> None:
    """This function checks that concurrent downloads from several threads are spaced, not simultaneous."""
    wb = WorldBankCommodities()
    wb._url_cache = {"monthly": _URL}
    monkeypatch.setattr(time, "monotonic", lambda: 1000.0)
    monkeypatch.setattr(wb.session, "get", lambda *_a, **_k: _response(200))
    threads = [
        threading.Thread(target=wb._download_workbook, args=("monthly",))
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(throttle_waits) == 3


def test_long_retry_after_is_not_cut_short(
    monkeypatch: pytest.MonkeyPatch,
    retry_sleeps: list[float],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """This function checks that a Retry-After above 120s is not retried early; the 429 is raised."""
    wb = WorldBankCommodities()
    wb._url_cache = {"monthly": _URL}
    calls: list[int] = []

    def get(*_args: object, **_kwargs: object) -> requests.Response:
        calls.append(1)
        return _response(429, b"slow down", retry_after="3600")

    monkeypatch.setattr(wb.session, "get", get)
    with (
        caplog.at_level(logging.WARNING, logger="worldbank_commodities"),
        pytest.raises(requests.HTTPError, match="429"),
    ):
        wb._download_workbook("monthly")
    assert calls == [1]
    assert retry_sleeps == []
    assert "longer than 120s; not retrying" in caplog.text


@pytest.mark.parametrize(
    ("status", "header", "expected"),
    [
        (429, "121", True),
        (503, "120", False),
        (500, "500", False),  # only 429/503 carry a honoured Retry-After
        (429, None, False),
        (429, "Wed, 21 Oct 2026 07:28:00 GMT", False),
    ],
)
def test_retry_after_too_long(status: int, header: str | None, expected: bool) -> None:
    """This function checks that only a numeric Retry-After over 120s on 429/503 ends the retries."""
    assert client_module._retry_after_too_long(status, header) is expected


def test_real_throttle_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    """This function checks that the seam sleeps through ``time.sleep``."""
    waits: list[float] = []
    monkeypatch.setattr(time, "sleep", waits.append)
    _REAL_THROTTLE_SLEEP(0.5)
    assert waits == [0.5]
