"""Tests for :mod:`worldbank_commodities.models`."""

from __future__ import annotations

from worldbank_commodities import Commodity


def test_commodity_str() -> None:
    """``Commodity`` renders as ``name (unit)``."""
    assert str(Commodity("Crude oil, Brent", "$/bbl")) == "Crude oil, Brent ($/bbl)"
