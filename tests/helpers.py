"""
This module provides shared test helpers: a synthetic Pink Sheet workbook and a fake response.

The tests never touch the network: a synthetic in-memory workbook that mimics
the real Pink Sheet layout is built once and fed to the client either by
monkeypatching :meth:`WorldBankCommodities._download_workbook` or by stubbing
the ``requests.Session`` used for HTTP.
"""

from __future__ import annotations  # For postponed evaluation of annotations

from typing import TYPE_CHECKING  # For imports needed only by the type checker

import pandas as pd  # For the expected frames and dtypes
from openpyxl import load_workbook  # For reading back the written workbook

if TYPE_CHECKING:
    from pathlib import Path  # For the workbook path type hint

# Column layout of the fake sheet: (commodity name, unit).
FAKE_COLUMNS = [
    ("Crude oil, Brent", "($/bbl)"),
    ("Natural gas, Europe", "($/mmbtu)"),
]


def price_rows(periods: list[str]) -> list[list[object]]:
    """This function builds the price-sheet rows: title rows, a name row, a unit row, data."""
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
    """This function checks the exact tidy columns, their order, dtypes and index."""
    assert list(frame.columns) == ["date", dim, "value", "unit"]
    assert frame["date"].dtype == "datetime64[ns]"
    assert frame[dim].dtype == "string"
    assert frame["value"].dtype == "float64"
    assert frame["unit"].dtype == "string"
    assert frame.index.tolist() == list(range(len(frame)))


# Formula-like text that a third-party source could put in a value, a column
# name or the index name; an Excel export must keep each one as plain text.
FORMULA_VALUE = '=HYPERLINK("http://x","y")'
FORMULA_COLUMN = "=1+1"
FORMULA_INDEX = "=2+2"


def formula_frame(wide: bool) -> pd.DataFrame:
    """
    This function builds a prices-shaped frame whose text starts with ``=``.

    The long shape has a ``date`` column; the wide shape a date index named
    :data:`FORMULA_INDEX`. Both carry :data:`FORMULA_VALUE` as a value and
    :data:`FORMULA_COLUMN` as a column name.
    """
    dates = pd.to_datetime(["2024-01-01"])
    if wide:
        return pd.DataFrame(
            {FORMULA_COLUMN: [FORMULA_VALUE]},
            index=pd.DatetimeIndex(dates, name=FORMULA_INDEX),
        )
    return pd.DataFrame(
        {
            "date": dates,
            "commodity": [FORMULA_VALUE],
            FORMULA_COLUMN: [1.0],
        }
    )


def assert_formulas_are_text(path: Path | str, sheet: str, wide: bool) -> None:
    """This function checks that every ``=`` string in the workbook was stored as text."""
    cells = [
        cell
        for row in load_workbook(path)[sheet].iter_rows()
        for cell in row
        if isinstance(cell.value, str) and cell.value.startswith("=")
    ]
    expected = {FORMULA_VALUE, FORMULA_COLUMN}
    if wide:
        expected.add(FORMULA_INDEX)
    assert {cell.value for cell in cells} == expected
    assert {cell.data_type for cell in cells} == {"s"}
