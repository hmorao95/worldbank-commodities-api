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
    DEFAULT_CACHE_DIR: Default ``cache_dir`` (``~/.cache/worldbank_commodities``); pass
        ``cache_dir=None`` instead to turn the on-disk cache off.
    main: Entry point for the ``python-fire`` command-line interface.
"""

from __future__ import annotations

from worldbank_commodities.core import (
    DEFAULT_CACHE_DIR,
    Commodity,
    WorldBankCommodities,
    main,
)

__all__ = ["DEFAULT_CACHE_DIR", "Commodity", "WorldBankCommodities", "main"]
