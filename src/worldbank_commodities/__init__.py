"""
Public package interface for :mod:`worldbank_commodities`.

This package wraps the World Bank "Pink Sheet" (Commodity Markets) price data.
The implementation lives in :mod:`worldbank_commodities.core`; the names most
callers need are re-exported here so that a simple
``from worldbank_commodities import WorldBankCommodities`` is enough to get
started.

Exports:
    Commodity: Immutable metadata (name and unit) for one price series.
    WorldBankCommodities: The main client for discovering, downloading and
        parsing the price workbooks.
    main: Entry point for the ``python-fire`` command-line interface.
"""

from __future__ import annotations

from worldbank_commodities.core import Commodity, WorldBankCommodities, main

__all__ = ["Commodity", "WorldBankCommodities", "main"]
