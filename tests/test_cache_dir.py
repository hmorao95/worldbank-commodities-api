"""
Tests for what ``cache_dir`` means: default directory, explicit path, or off.

``tests/conftest.py`` points ``Path.home`` at ``fake_home``, so the default
directory resolves inside it and the real home directory is never touched.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import fire
import pytest

import test_retries as base
from worldbank_commodities import DEFAULT_CACHE_DIR, WorldBankCommodities, core

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

_FILE = "CMO-monthly.xlsx"


def _client(
    monkeypatch: pytest.MonkeyPatch, cache_dir: object = ...
) -> tuple[WorldBankCommodities, base._Script]:
    """
    Build a client whose session answers every GET with the workbook bytes.

    Args:
        monkeypatch (pytest.MonkeyPatch): Stubs the session's ``get``.
        cache_dir (object): Passed through as ``cache_dir`` (omitted if ``...``).

    Returns:
        tuple[WorldBankCommodities, base._Script]: The client and its script.
    """
    kwargs: dict[str, Any] = {} if cache_dir is ... else {"cache_dir": cache_dir}
    wb = WorldBankCommodities(**kwargs)
    wb._url_cache = {"monthly": base._URL}
    script = base._Script()
    monkeypatch.setattr(wb.session, "get", script)
    return wb, script


def _fetch_twice(wb: WorldBankCommodities) -> None:
    """Download the monthly workbook twice through the client's choke point."""
    for _ in range(2):
        assert wb._download_workbook("monthly") == base._BODY


def test_no_argument_caches_in_default_dir(
    monkeypatch: pytest.MonkeyPatch, fake_home: Path
) -> None:
    """Omitting cache_dir caches under ~/.cache/worldbank_commodities."""
    wb, script = _client(monkeypatch)
    default = fake_home / ".cache" / "worldbank_commodities"
    assert WorldBankCommodities(cache_dir=DEFAULT_CACHE_DIR).cache_dir == default
    assert wb.cache_dir == default
    _fetch_twice(wb)
    assert script.calls == 1
    assert (default / _FILE).read_bytes() == base._BODY


def test_none_disables_cache(
    monkeypatch: pytest.MonkeyPatch, fake_home: Path, tmp_path: Path
) -> None:
    """cache_dir=None caches nothing and creates no directory."""
    wb, script = _client(monkeypatch, None)
    assert wb.cache_dir is None
    _fetch_twice(wb)
    assert script.calls == 2
    assert not any(fake_home.iterdir())
    assert not any(tmp_path.iterdir())


def test_empty_string_disables_cache(
    monkeypatch: pytest.MonkeyPatch, fake_home: Path
) -> None:
    """Any other falsy value still turns the cache off."""
    wb, script = _client(monkeypatch, "")
    assert wb.cache_dir is None
    _fetch_twice(wb)
    assert script.calls == 2
    assert not any(fake_home.iterdir())


def test_explicit_path_is_used(
    monkeypatch: pytest.MonkeyPatch, fake_home: Path, tmp_path: Path
) -> None:
    """An explicit directory is created and used instead of the default."""
    target = tmp_path / "cache"
    wb, script = _client(monkeypatch, str(target))
    assert wb.cache_dir == target
    _fetch_twice(wb)
    assert script.calls == 1
    assert (target / _FILE).read_bytes() == base._BODY
    assert not any(fake_home.iterdir())


def test_default_sentinel_is_public() -> None:
    """DEFAULT_CACHE_DIR is exported and reads as its name."""
    assert repr(DEFAULT_CACHE_DIR) == "DEFAULT_CACHE_DIR"


@pytest.fixture
def _restore_logger() -> Iterator[None]:
    """Remove the handlers the CLI attaches, so later tests are unaffected."""
    log = logging.getLogger("worldbank_commodities")
    handlers, level = list(log.handlers), log.level
    yield
    for handler in list(log.handlers):
        if handler not in handlers:
            log.removeHandler(handler)
            handler.close()
    log.setLevel(level)


@pytest.mark.usefixtures("_restore_logger")
def test_cli_caches_in_default_dir(fake_home: Path) -> None:
    """The CLI's client keeps caching in the default directory."""
    facade = fire.Fire(core._Cli, command=[])
    default = fake_home / ".cache" / "worldbank_commodities"
    assert facade._wb.cache_dir == default
    assert default.is_dir()
