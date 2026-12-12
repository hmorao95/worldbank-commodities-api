"""
Public package interface for :mod:`worldbank_commodities`.

This package wraps the World Bank "Pink Sheet" (Commodity Markets) price data.
The client lives in :mod:`worldbank_commodities.client`, the value types in
:mod:`worldbank_commodities.models` and the command line in
:mod:`worldbank_commodities.cli`; the names most callers need are re-exported
here so that a simple
``from worldbank_commodities import WorldBankCommodities`` is enough to get
started.

Exports:
    Commodity: Immutable metadata (name and unit) for one price series.
    WorldBankCommodities: The main client for discovering, downloading and
        parsing the price workbooks.
    RATE_LIMIT: The request limit the client keeps to (one request per
        second per host; the World Bank publishes no number).
    RateLimit: The type of :data:`RATE_LIMIT`.
    RateLimitError: Raised when a faster ``requests_per_second`` is asked for.
    main: Entry point for the ``python-fire`` command-line interface.
"""

from __future__ import annotations

from worldbank_commodities.cli import main
from worldbank_commodities.client import RATE_LIMIT, WorldBankCommodities
from worldbank_commodities.exceptions import RateLimitError
from worldbank_commodities.models import Commodity, RateLimit

#: The package version (kept equal to pyproject.toml and CITATION.cff).
__version__ = "0.10.0"

__all__ = [
    "RATE_LIMIT",
    "Commodity",
    "RateLimit",
    "RateLimitError",
    "WorldBankCommodities",
    "main",
]
