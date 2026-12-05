"""
Shared pytest fixtures.

The default ``cache_dir`` resolves to ``Path.home() / ".cache" / "worldbank_commodities"``
when a client is built, so any test that builds a client (or the CLI) without
an explicit cache directory would write to the real home directory. The
autouse fixture below points ``Path.home`` at a fresh temporary directory for
every test, so no test can create or touch the real cache.

The request throttle is shared per host across the whole process, so the
autouse ``throttle_waits`` fixture gives every test a fresh history and records
the throttle's sleeps instead of sleeping.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from worldbank_commodities import core


@pytest.fixture(autouse=True)
def fake_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """
    Redirect ``Path.home()`` to an empty per-test temporary directory.

    A separate directory from ``tmp_path``, so tests that inspect
    ``tmp_path`` see only what they wrote there.

    Args:
        tmp_path_factory (pytest.TempPathFactory): Makes the directory.
        monkeypatch (pytest.MonkeyPatch): Patches ``Path.home``.

    Returns:
        Path: The stand-in home directory.
    """
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setattr(Path, "home", classmethod(lambda _cls: home))
    return home


@pytest.fixture(autouse=True)
def throttle_waits(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """
    Reset the per-host request history and record throttle sleeps.

    Args:
        monkeypatch (pytest.MonkeyPatch): Swaps the history and the sleep.

    Returns:
        list[float]: The throttle's waits, in order.
    """
    waits: list[float] = []
    monkeypatch.setattr(core, "_HOSTS", {})
    monkeypatch.setattr(core, "_throttle_sleep", waits.append)
    return waits
