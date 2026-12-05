"""
Shared pytest fixtures.

The request throttle is shared per host across the whole process, so the
autouse ``throttle_waits`` fixture gives every test a fresh history and records
the throttle's sleeps instead of sleeping.
"""

from __future__ import annotations

import pytest

from worldbank_commodities import core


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
