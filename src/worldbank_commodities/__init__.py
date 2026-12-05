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
    RATE_LIMIT: The request limit the client keeps to (one request per
        second per host; the World Bank publishes no number).
    RateLimit: The type of :data:`RATE_LIMIT`.
    RateLimitError: Raised when a faster ``requests_per_second`` is asked for.
    main: Entry point for the ``python-fire`` command-line interface.
"""

from __future__ import annotations

from worldbank_commodities.core import (
    DEFAULT_CACHE_DIR,
    RATE_LIMIT,
    Commodity,
    RateLimit,
    RateLimitError,
    WorldBankCommodities,
    main,
)

__all__ = [
    "DEFAULT_CACHE_DIR",
    "RATE_LIMIT",
    "Commodity",
    "RateLimit",
    "RateLimitError",
    "WorldBankCommodities",
    "main",
]
