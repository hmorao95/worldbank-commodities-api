"""Shared fixtures: no real throttle waits, a fresh package logger, and a client on the synthetic workbook."""

from __future__ import annotations

import io
import logging
from typing import TYPE_CHECKING

import pandas as pd
import pytest

from helpers import price_rows
from worldbank_commodities import WorldBankCommodities
from worldbank_commodities import cli as cli_module
from worldbank_commodities import client as client_module

if TYPE_CHECKING:
    from collections.abc import Iterator


def _index_rows(periods: list[str]) -> list[list[object]]:
    """Build an index-sheet block: title rows, a name row, then data."""
    rows: list[list[object]] = [
        ["World Bank Commodity Price Data (The Pink Sheet)", None, None],
        [None, None, None],
        [None, "Energy", "Non-energy"],  # single-row staircase of index names
    ]
    for i, period in enumerate(periods):
        rows.append([period, 100.0 + i, 90.0 + i])
    return rows


_DESCRIPTION_ROWS: list[list[object]] = [
    ["World Bank Commodity Price Data (The Pink Sheet)", None],
    ["Series Description", None],
    ["Energy", None],  # group header
    ["*", "Crude oil, average spot price of Brent, Dubai and WTI"],
    [None, "Coal (Australia), thermal, f.o.b. Newcastle"],
    ["Agriculture", None],  # group header
    ["*", "Cocoa (ICCO), International Cocoa Organization daily price"],
]


def _build_multisheet_bytes(
    prices_sheet: str, index_sheet: str, periods: list[str]
) -> bytes:
    """Build a workbook with price, index and Description sheets."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(price_rows(periods)).to_excel(
            writer, sheet_name=prices_sheet, header=False, index=False
        )
        pd.DataFrame(_index_rows(periods)).to_excel(
            writer, sheet_name=index_sheet, header=False, index=False
        )
        pd.DataFrame(_DESCRIPTION_ROWS).to_excel(
            writer, sheet_name="Description", header=False, index=False
        )
    return buffer.getvalue()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> WorldBankCommodities:
    """Return a client wired to synthetic workbooks."""
    wb = WorldBankCommodities()

    monthly = _build_multisheet_bytes(
        "Monthly Prices", "Monthly Indices", ["1960M01", "1960M02", "1960M03"]
    )
    annual = _build_multisheet_bytes(
        "Annual Prices (Nominal)", "Annual Indices (Nominal)", ["1960", "1961", "1962"]
    )

    def _fake_download(self: WorldBankCommodities, freq: str) -> bytes:
        return annual if freq.startswith("annual") else monthly

    # Replace the network layer with our in-memory workbooks.
    monkeypatch.setattr(WorldBankCommodities, "_download_workbook", _fake_download)
    return wb


@pytest.fixture(autouse=True)
def _reset_package_logger() -> Iterator[None]:
    """Undo any CLI logging setup a test made, so tests stay independent."""
    yield
    log = logging.getLogger("worldbank_commodities")
    for handler in list(log.handlers):
        if getattr(handler, cli_module._CLI_HANDLER_FLAG, False):
            log.removeHandler(handler)
            handler.close()
    log.setLevel(logging.NOTSET)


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
    monkeypatch.setattr(client_module, "_HOSTS", {})
    monkeypatch.setattr(client_module, "_throttle_sleep", waits.append)
    return waits
