"""Shared test helpers: a synthetic Pink Sheet workbook and a fake response.

The tests never touch the network: a synthetic in-memory workbook that mimics
the real Pink Sheet layout is built once and fed to the client either by
monkeypatching :meth:`WorldBankCommodities._download_workbook` or by stubbing
the ``requests.Session`` used for HTTP.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pandas as pd

# Column layout of the fake sheet: (commodity name, unit).
FAKE_COLUMNS = [
    ("Crude oil, Brent", "($/bbl)"),
    ("Natural gas, Europe", "($/mmbtu)"),
]


def price_rows(periods: list[str]) -> list[list[object]]:
    """Build the price-sheet rows: title rows, a name row, a unit row, data."""
    rows: list[list[object]] = [
        ["World Bank Commodity Price Data (The Pink Sheet)", None, None],
        ["some description", None, None],
        [None, None, None],
        ["Updated on ...", None, None],
        [None, FAKE_COLUMNS[0][0], FAKE_COLUMNS[1][0]],  # names row
        [None, FAKE_COLUMNS[0][1], FAKE_COLUMNS[1][1]],  # units row
    ]
    # Data rows; inject an NA token ("…") in the second series' first period.
    for i, period in enumerate(periods):
        brent = 10.0 + i
        gas = "…" if i == 0 else 1.0 + i
        rows.append([period, brent, gas])
    return rows


TIDY_PRICE_COLUMNS = ["date", "commodity", "value", "unit"]


def assert_tidy(frame: pd.DataFrame, dim: str) -> None:
    """Check the exact tidy columns, their order, dtypes and index."""
    assert list(frame.columns) == ["date", dim, "value", "unit"]
    assert frame["date"].dtype == "datetime64[ns]"
    assert frame[dim].dtype == "string"
    assert frame["value"].dtype == "float64"
    assert frame["unit"].dtype == "string"
    assert frame.index.tolist() == list(range(len(frame)))
