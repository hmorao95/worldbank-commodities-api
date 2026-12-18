"""This module tests :mod:`worldbank_commodities.models`."""

from __future__ import annotations  # For postponed evaluation of annotations

from worldbank_commodities import Commodity  # For the value type under test


def test_commodity_str() -> None:
    """This function checks that ``Commodity`` renders as ``name (unit)``."""
    assert str(Commodity("Crude oil, Brent", "$/bbl")) == "Crude oil, Brent ($/bbl)"
