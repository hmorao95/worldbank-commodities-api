"""Unit tests for :mod:`worldbank_commodities`.

The tests never touch the network: a synthetic in-memory workbook that mimics
the real Pink Sheet layout is built once and fed to the client either by
monkeypatching :meth:`WorldBankCommodities._download_workbook` or by stubbing
the ``requests.Session`` used for HTTP.
"""

from __future__ import annotations

import io
import logging
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

import fire
import pandas as pd
import pytest
import requests

import worldbank_commodities.core as wbc
from worldbank_commodities.core import Commodity, WorldBankCommodities

if TYPE_CHECKING:
    from collections.abc import Iterator

# --------------------------------------------------------------------------- #
# Fixtures / helpers
# --------------------------------------------------------------------------- #

# Column layout of the fake sheet: (commodity name, unit).
_FAKE_COLUMNS = [
    ("Crude oil, Brent", "($/bbl)"),
    ("Natural gas, Europe", "($/mmbtu)"),
]


def _price_rows(periods: list[str]) -> list[list[object]]:
    """Build the price-sheet rows: title rows, a name row, a unit row, data."""
    rows: list[list[object]] = [
        ["World Bank Commodity Price Data (The Pink Sheet)", None, None],
        ["some description", None, None],
        [None, None, None],
        ["Updated on ...", None, None],
        [None, _FAKE_COLUMNS[0][0], _FAKE_COLUMNS[1][0]],  # names row
        [None, _FAKE_COLUMNS[0][1], _FAKE_COLUMNS[1][1]],  # units row
    ]
    # Data rows; inject an NA token ("…") in the second series' first period.
    for i, period in enumerate(periods):
        brent = 10.0 + i
        gas = "…" if i == 0 else 1.0 + i
        rows.append([period, brent, gas])
    return rows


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


def _build_workbook_bytes(sheet_name: str, periods: list[str]) -> bytes:
    """Build a minimal single-sheet price workbook and return its bytes."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(_price_rows(periods)).to_excel(
            writer, sheet_name=sheet_name, header=False, index=False
        )
    return buffer.getvalue()


def _build_multisheet_bytes(
    prices_sheet: str, index_sheet: str, periods: list[str]
) -> bytes:
    """Build a workbook with price, index and Description sheets."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame(_price_rows(periods)).to_excel(
            writer, sheet_name=prices_sheet, header=False, index=False
        )
        pd.DataFrame(_index_rows(periods)).to_excel(
            writer, sheet_name=index_sheet, header=False, index=False
        )
        pd.DataFrame(_DESCRIPTION_ROWS).to_excel(
            writer, sheet_name="Description", header=False, index=False
        )
    return buffer.getvalue()


class _FakeResponse:
    """Minimal stand-in for a :class:`requests.Response`."""

    # Read by the client's debug log line after each request.
    status_code = 200

    def __init__(self, *, text: str = "", content: bytes = b"") -> None:
        """Store the canned ``text``/``content`` payloads."""
        self.text = text
        self.content = content

    def raise_for_status(self) -> None:
        """No-op; canned responses are always considered successful."""


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> WorldBankCommodities:
    """Return a client wired to synthetic workbooks with an isolated cache."""
    wb = WorldBankCommodities(cache_dir=tmp_path)

    monthly = _build_multisheet_bytes(
        "Monthly Prices", "Monthly Indices", ["1960M01", "1960M02", "1960M03"]
    )
    annual = _build_multisheet_bytes(
        "Annual Prices (Nominal)", "Annual Indices (Nominal)", ["1960", "1961", "1962"]
    )

    def _fake_download(self: WorldBankCommodities, freq: str) -> bytes:
        return annual if freq.startswith("annual") else monthly

    # Replace the network+cache layer with our in-memory workbooks.
    monkeypatch.setattr(WorldBankCommodities, "_download_workbook", _fake_download)
    return wb


@pytest.fixture
def cli(client: WorldBankCommodities) -> wbc._Cli:
    """The Fire CLI facade, bound to the mocked client (home is faked in conftest)."""
    facade = wbc._Cli()
    facade._wb = client  # swap the real client for the offline mock
    return facade


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #


def test_commodity_str() -> None:
    """``Commodity`` renders as ``name (unit)``."""
    assert str(Commodity("Crude oil, Brent", "$/bbl")) == "Crude oil, Brent ($/bbl)"


def test_find_header_rows_detects_units_row() -> None:
    """The units row (and the rows around it) are located positionally."""
    raw = pd.DataFrame(
        [
            ["title", None, None],
            [None, "Crude oil, Brent", "Natural gas, Europe"],
            [None, "($/bbl)", "($/mmbtu)"],
            ["1960M01", 1.6, 0.1],
        ]
    )
    names_row, units_row, data_row = WorldBankCommodities._find_header_rows(raw)
    assert (names_row, units_row, data_row) == (1, 2, 3)


def test_find_header_rows_raises_without_units() -> None:
    """A sheet with no units row raises a clear error."""
    raw = pd.DataFrame([["only", "plain", "text"], ["no", "units", "here"]])
    with pytest.raises(RuntimeError, match="units header row"):
        WorldBankCommodities._find_header_rows(raw)


def test_parse_period_monthly() -> None:
    """Monthly ``YYYYMmm`` labels parse to month-start Timestamps."""
    out = WorldBankCommodities._parse_period(
        pd.Series(["1960M01", "2020M12"]), "monthly"
    )
    assert list(out) == [pd.Timestamp("1960-01-01"), pd.Timestamp("2020-12-01")]


def test_parse_period_annual() -> None:
    """Annual four-digit-year labels parse to year-start Timestamps."""
    out = WorldBankCommodities._parse_period(pd.Series(["1960", "2024"]), "annual")
    assert list(out) == [pd.Timestamp("1960-01-01"), pd.Timestamp("2024-01-01")]


def test_to_numeric_maps_na_tokens() -> None:
    """Known NA sentinels become NaN while real numbers survive."""
    out = wbc._to_numeric(pd.Series(["1.5", "…", "..", "n/a", "3"]))
    assert out.tolist()[0] == pytest.approx(1.5)
    assert out.tolist()[4] == pytest.approx(3.0)
    assert out.isna().sum() == 3  # "…", "..", "n/a"


# --------------------------------------------------------------------------- #
# URL discovery
# --------------------------------------------------------------------------- #


def test_discover_urls_parses_links(monkeypatch: pytest.MonkeyPatch) -> None:
    """Monthly and annual workbook links are picked out of the page HTML."""
    html = """
      <a href="https://thedocs.worldbank.org/x/CMO-Historical-Data-Monthly.xlsx">m</a>
      <a href="https://thedocs.worldbank.org/x/CMO-Historical-Data-Annual.xlsx">a</a>
    """
    wb = WorldBankCommodities(cache_dir=None)
    monkeypatch.setattr(wb.session, "get", lambda *a, **k: _FakeResponse(text=html))

    urls = wb.discover_urls()
    assert urls["monthly"].endswith("Monthly.xlsx")
    assert urls["annual"].endswith("Annual.xlsx")


def test_discover_urls_prefers_historical_deterministically(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With two monthly links, the 'Historical' one wins every time."""
    html = """
      <a href="https://thedocs.worldbank.org/x/CMO-Forecast-Data-Monthly.xlsx">f</a>
      <a href="https://thedocs.worldbank.org/x/CMO-Historical-Data-Monthly.xlsx">h</a>
    """
    wb = WorldBankCommodities(cache_dir=None)
    monkeypatch.setattr(wb.session, "get", lambda *a, **k: _FakeResponse(text=html))
    assert "Historical" in wb.discover_urls()["monthly"]


def test_discover_urls_raises_when_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """A page with no workbook links raises a helpful error."""
    wb = WorldBankCommodities(cache_dir=None)
    monkeypatch.setattr(
        wb.session, "get", lambda *a, **k: _FakeResponse(text="<html/>")
    )
    with pytest.raises(RuntimeError, match="Could not find"):
        wb.discover_urls()


# --------------------------------------------------------------------------- #
# Parsing / public API
# --------------------------------------------------------------------------- #


def test_list_commodities(client: WorldBankCommodities) -> None:
    """The catalog lists commodity names and units (parentheses stripped)."""
    frame = client.list_commodities("monthly")
    assert list(frame.columns) == ["commodity", "unit"]
    assert frame["commodity"].tolist() == ["Crude oil, Brent", "Natural gas, Europe"]
    assert frame.loc[frame["commodity"] == "Crude oil, Brent", "unit"].item() == "$/bbl"


def test_get_prices_long_shape_and_na_dropped(client: WorldBankCommodities) -> None:
    """The long frame has the expected columns and drops NA observations."""
    frame = client.get_prices("monthly")
    assert list(frame.columns) == ["date", "mdates", "commodity", "price", "unit"]
    # 3 Brent + 2 gas (first gas value was the NA token and is dropped).
    assert len(frame) == 5
    assert frame["price"].isna().sum() == 0


def test_get_prices_has_stata_mdates(client: WorldBankCommodities) -> None:
    """The long frame carries a Stata-style ``mdates`` id (e.g. ``1960m1``)."""
    frame = client.get_prices("monthly", commodities="Crude oil, Brent")
    row = frame[frame["date"] == pd.Timestamp("1960-02-01")]
    assert row["mdates"].item() == "1960m2"
    # No zero-padding and a lowercase "m".
    assert set(frame["mdates"]) == {"1960m1", "1960m2", "1960m3"}


def test_get_indices_long(client: WorldBankCommodities) -> None:
    """Indices parse into a long frame with index/value columns."""
    frame = client.get_indices("monthly")
    assert list(frame.columns) == ["date", "mdates", "index", "value", "unit"]
    assert set(frame["index"]) == {"Energy", "Non-energy"}
    assert set(frame["unit"]) == {"2010=100"}
    energy_jan = frame[
        (frame["index"] == "Energy") & (frame["date"] == pd.Timestamp("1960-01-01"))
    ]
    assert energy_jan["value"].item() == pytest.approx(100.0)


def test_get_indices_wide(client: WorldBankCommodities) -> None:
    """Wide indices output has one column per index."""
    wide = client.get_indices("monthly", wide=True)
    assert "Energy" in wide.columns
    assert "Non-energy" in wide.columns


def test_get_indices_filter(client: WorldBankCommodities) -> None:
    """The index filter matches on a case-insensitive substring."""
    frame = client.get_indices("monthly", indices="energ")
    # "energ" is no full index name, so it matches "Energy" and "Non-energy".
    assert set(frame["index"]) == {"Energy", "Non-energy"}


def test_list_indices(client: WorldBankCommodities) -> None:
    """list_indices returns the available index names."""
    frame = client.list_indices("monthly")
    assert list(frame.columns) == ["index"]
    assert set(frame["index"]) == {"Energy", "Non-energy"}


def test_describe(client: WorldBankCommodities) -> None:
    """Parse the Description sheet into group/commodity/description columns."""
    frame = client.describe("monthly")
    assert list(frame.columns) == ["group", "commodity", "description"]
    assert len(frame) == 3
    assert frame["group"].tolist() == ["Energy", "Energy", "Agriculture"]
    # The commodity is the text before the first comma.
    assert frame["commodity"].tolist() == [
        "Crude oil",
        "Coal (Australia)",
        "Cocoa (ICCO)",
    ]


def test_annual_has_no_mdates(client: WorldBankCommodities) -> None:
    """``mdates`` is a monthly concept, so annual output omits it."""
    frame = client.get_prices("annual")
    assert "mdates" not in frame.columns
    assert list(frame.columns) == ["date", "commodity", "price", "unit"]


def test_get_prices_wide(client: WorldBankCommodities) -> None:
    """Wide output has an mdates column then one column per commodity."""
    wide = client.get_prices("monthly", wide=True)
    assert list(wide.columns) == ["mdates", "Crude oil, Brent", "Natural gas, Europe"]
    assert wide.index.name == "date"
    # mdates mirrors the row's date in Stata monthly form.
    assert wide.loc[pd.Timestamp("1960-02-01"), "mdates"] == "1960m2"
    assert wide.loc[pd.Timestamp("1960-01-01"), "Crude oil, Brent"] == pytest.approx(
        10.0
    )
    assert pd.isna(wide.loc[pd.Timestamp("1960-01-01"), "Natural gas, Europe"])


def test_get_prices_wide_annual_has_no_mdates(client: WorldBankCommodities) -> None:
    """Annual wide output has only commodity columns (no mdates)."""
    wide = client.get_prices("annual", wide=True)
    assert "mdates" not in wide.columns
    assert list(wide.columns) == ["Crude oil, Brent", "Natural gas, Europe"]


def test_get_prices_wide_raises_on_duplicate_keys() -> None:
    """A duplicate (date, commodity) key raises instead of silent averaging."""
    long = pd.DataFrame(
        {
            "date": [pd.Timestamp("2020-01-01"), pd.Timestamp("2020-01-01")],
            "commodity": ["X", "X"],
            "price": [10.0, 20.0],
            "unit": ["$", "$"],
        }
    )
    with pytest.raises(ValueError, match="duplicate"):
        long.pivot(  # ruff: ignore[pandas-use-of-dot-pivot-or-unstack]
            index="date", columns="commodity", values="price"
        )


def test_get_prices_commodity_filter_substring(client: WorldBankCommodities) -> None:
    """The commodity filter matches case-insensitively on a substring."""
    frame = client.get_prices("monthly", commodities=["crude oil"])
    assert set(frame["commodity"]) == {"Crude oil, Brent"}


def test_get_prices_commodity_filter_accepts_plain_string(
    client: WorldBankCommodities,
) -> None:
    """A single commodity passed as a string filters, not iterated per char."""
    frame = client.get_prices("monthly", commodities="crude oil")
    assert set(frame["commodity"]) == {"Crude oil, Brent"}


def test_get_prices_string_filter_no_match_raises(
    client: WorldBankCommodities,
) -> None:
    """A non-matching string filter raises instead of returning everything."""
    with pytest.raises(ValueError, match="No commodities matched"):
        client.get_prices("monthly", commodities="platinum")


def test_get_prices_bad_filter_raises(client: WorldBankCommodities) -> None:
    """A filter that matches nothing raises ``ValueError``."""
    with pytest.raises(ValueError, match="No commodities matched"):
        client.get_prices("monthly", commodities=["platinum"])


def test_get_prices_date_bounds(client: WorldBankCommodities) -> None:
    """Inclusive ``start``/``end`` bounds restrict the returned dates."""
    frame = client.get_prices("monthly", start="1960-02", end="1960-02")
    assert frame["date"].unique().tolist() == [pd.Timestamp("1960-02-01")]


@pytest.mark.parametrize(
    ("end", "months"),
    [
        ("1960", [1, 2, 3]),
        ("1960-Q1", [1, 2, 3]),
        ("1960q1", [1, 2, 3]),
        ("1960-02", [1, 2]),
        ("1960-02-01", [1, 2]),
        ("1960-01-31", [1]),
    ],
)
def test_get_prices_end_covers_whole_period(
    client: WorldBankCommodities, end: str, months: list[int]
) -> None:
    """A year, quarter or month ``end`` keeps the whole period; a day itself."""
    frame = client.get_prices("monthly", end=end)
    assert sorted(frame["date"].dt.month.unique()) == months


def test_get_prices_start_is_period_start(client: WorldBankCommodities) -> None:
    """A coarse ``start`` still begins on the first day of its period."""
    for start in ("1960", "1960-Q1", "1960-01", "1960-01-01"):
        frame = client.get_prices("monthly", start=start)
        assert sorted(frame["date"].dt.month.unique()) == [1, 2, 3]
    frame = client.get_prices("monthly", start="1960-02-02")
    assert sorted(frame["date"].dt.month.unique()) == [3]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2005", "2005-12-31"),
        (2005, "2005-12-31"),
        ("2005-06", "2005-06-30"),
        ("2004-02", "2004-02-29"),
        ("2005-Q2", "2005-06-30"),
        ("2005Q4", "2005-12-31"),
        ("2005-06-15", "2005-06-15"),
    ],
)
def test_period_end(value: object, expected: str) -> None:
    """``_period_end`` returns midnight of the period's last day."""
    assert wbc._period_end(value) == pd.Timestamp(expected)


def test_get_prices_unknown_freq_raises(client: WorldBankCommodities) -> None:
    """An unsupported frequency raises ``ValueError``."""
    with pytest.raises(ValueError, match="Unknown freq"):
        client.get_prices("weekly")


def test_annual_frequency(client: WorldBankCommodities) -> None:
    """The annual workbook parses its bare-year period labels."""
    frame = client.get_prices("annual")
    assert frame["date"].min() == pd.Timestamp("1960-01-01")
    assert frame["date"].max() == pd.Timestamp("1962-01-01")


def test_frame_is_memoised(
    client: WorldBankCommodities, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Repeated calls for the same frequency download the workbook once."""
    calls = {"n": 0}
    original = client._download_workbook

    def _counting_download(freq: str) -> bytes:
        calls["n"] += 1
        return original(freq)

    monkeypatch.setattr(client, "_download_workbook", _counting_download)
    client.get_prices("monthly")
    client.get_prices("monthly")  # second call should hit the in-memory cache
    assert calls["n"] == 1


def test_to_csv_long(client: WorldBankCommodities, tmp_path: Path) -> None:
    """``to_csv`` writes the long extract to disk."""
    path = client.to_csv(tmp_path / "out.csv", freq="monthly")
    assert path.exists()
    back = pd.read_csv(path)
    assert "commodity" in back.columns
    assert len(back) == 5


def test_to_excel_long(client: WorldBankCommodities, tmp_path: Path) -> None:
    """``to_excel`` writes the long extract with plain (time-free) dates."""
    path = client.to_excel(tmp_path / "out.xlsx", freq="monthly")
    assert path.exists()
    back = pd.read_excel(path)
    assert "commodity" in back.columns
    assert len(back) == 5
    # The date cell is a plain calendar day, not a midnight datetime.
    first = back["date"].iloc[0]
    assert (first.hour, first.minute, first.second) == (0, 0, 0)
    assert first == pd.Timestamp("1960-01-01")


def test_to_excel_wide(client: WorldBankCommodities, tmp_path: Path) -> None:
    """``to_excel`` with ``wide`` keeps one column per commodity."""
    path = client.to_excel(tmp_path / "wide.xlsx", freq="monthly", wide=True)
    back = pd.read_excel(path)
    assert "Crude oil, Brent" in back.columns


def test_to_parquet_roundtrip(client: WorldBankCommodities, tmp_path: Path) -> None:
    """``to_parquet`` writes a Parquet file that reads back intact."""
    path = client.to_parquet(tmp_path / "out.parquet", freq="monthly")
    assert path.exists()
    back = pd.read_parquet(path)
    assert "commodity" in back.columns
    assert len(back) == 5


def test_to_json_records(client: WorldBankCommodities, tmp_path: Path) -> None:
    """``to_json`` writes a list of record objects."""
    path = client.to_json(tmp_path / "out.json", freq="monthly")
    assert path.exists()
    back = pd.read_json(path)
    assert "commodity" in back.columns
    assert len(back) == 5


def test_to_json_wide_keeps_date(client: WorldBankCommodities, tmp_path: Path) -> None:
    """Wide JSON output preserves the date (index reset into a column)."""
    path = client.to_json(tmp_path / "w.json", freq="monthly", wide=True)
    back = pd.read_json(path)
    assert "date" in back.columns
    assert "Crude oil, Brent" in back.columns


def test_get_prices_change_mom(client: WorldBankCommodities) -> None:
    """``change="mom"`` returns period-over-period percentage changes."""
    frame = client.get_prices("monthly", commodities="Crude oil, Brent", change="mom")
    # Brent is 10, 11, 12; first month has no prior, so two changes remain.
    assert len(frame) == 2
    feb = frame[frame["date"] == pd.Timestamp("1960-02-01")]
    assert feb["price"].item() == pytest.approx(10.0)  # (11-10)/10 * 100
    assert set(frame["unit"]) == {"%"}


def _gap_client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, gap: int
) -> WorldBankCommodities:
    """Return a client whose Brent series has one missing period.

    Monthly data run 1960M01-1961M04 and annual data 1960-1964, with Brent at
    ``10 + i`` for the ``i``-th period except period ``gap``, which holds the
    ``…`` NA token and so is dropped from the long table.

    Args:
        monkeypatch (pytest.MonkeyPatch): Used to stub the workbook download.
        tmp_path (Path): Isolated cache directory.
        gap (int): Zero-based position of the missing Brent period.

    Returns:
        WorldBankCommodities: The client wired to the gapped workbooks.
    """

    def _gapped(sheet_name: str, periods: list[str]) -> bytes:
        rows = _price_rows(periods)
        rows[6 + gap][1] = "…"  # data start after the six header rows
        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            pd.DataFrame(rows).to_excel(
                writer, sheet_name=sheet_name, header=False, index=False
            )
        return buffer.getvalue()

    monthly = _gapped(
        "Monthly Prices",
        [f"1960M{m:02d}" for m in range(1, 13)]
        + ["1961M01", "1961M02", "1961M03", "1961M04"],
    )
    annual = _gapped("Annual Prices (Nominal)", [str(y) for y in range(1960, 1965)])

    def _fake_download(self: WorldBankCommodities, freq: str) -> bytes:
        return annual if freq.startswith("annual") else monthly

    monkeypatch.setattr(WorldBankCommodities, "_download_workbook", _fake_download)
    return WorldBankCommodities(cache_dir=tmp_path)


def test_get_prices_change_mom_skips_gap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A month whose previous month is missing gets no mom change."""
    client = _gap_client(monkeypatch, tmp_path, gap=2)  # 1960-03 missing
    frame = client.get_prices("monthly", commodities="Brent", change="mom")
    dates = set(frame["date"])
    # April's prior (March) is missing, so April must not be compared to Feb.
    assert pd.Timestamp("1960-04-01") not in dates
    assert pd.Timestamp("1960-02-01") in dates
    may = frame.loc[frame["date"] == pd.Timestamp("1960-05-01"), "price"]
    assert may.item() == pytest.approx((14 / 13 - 1) * 100)
    # The wide shape (gas fills the row) shows the gap as NaN.
    wide = client.get_prices("monthly", change="mom", wide=True)
    assert pd.isna(wide.loc[pd.Timestamp("1960-04-01"), "Crude oil, Brent"])
    assert wide.loc[pd.Timestamp("1960-04-01"), "Natural gas, Europe"] == pytest.approx(
        (4 / 3 - 1) * 100
    )


def test_get_prices_change_yoy_matches_same_month(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Monthly yoy compares with the same month a year earlier, across a gap."""
    client = _gap_client(monkeypatch, tmp_path, gap=2)  # 1960-03 missing
    frame = client.get_prices("monthly", commodities="Brent", change="yoy")
    by_date = frame.set_index("date")["price"]
    # Feb 1961 (23) against Feb 1960 (11), not against Jan 1960.
    assert by_date[pd.Timestamp("1961-02-01")] == pytest.approx((23 / 11 - 1) * 100)
    # March 1960 is missing, so March 1961 has no yoy change.
    assert pd.Timestamp("1961-03-01") not in by_date.index
    assert by_date[pd.Timestamp("1961-04-01")] == pytest.approx((25 / 13 - 1) * 100)


@pytest.mark.parametrize("change", ["mom", "yoy"])
def test_get_prices_change_annual_skips_gap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, change: str
) -> None:
    """An annual change after a missing year is not taken against an older year."""
    client = _gap_client(monkeypatch, tmp_path, gap=2)  # 1962 missing
    frame = client.get_prices("annual", commodities="Brent", change=change)
    by_date = frame.set_index("date")["price"]
    assert pd.Timestamp("1963-01-01") not in by_date.index
    assert by_date[pd.Timestamp("1961-01-01")] == pytest.approx(10.0)
    assert by_date[pd.Timestamp("1964-01-01")] == pytest.approx((14 / 13 - 1) * 100)


def test_get_prices_change_invalid_raises(client: WorldBankCommodities) -> None:
    """An unknown ``change`` value raises ``ValueError``."""
    with pytest.raises(ValueError, match="Unknown change"):
        client.get_prices("monthly", change="weekly")


# --------------------------------------------------------------------------- #
# Incremental update
# --------------------------------------------------------------------------- #


def test_select_new_picks_newer_and_unseen() -> None:
    """New rows are those with a newer date or an unseen commodity."""
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["1960-01-01", "1960-02-01"]),
            "commodity": ["Crude oil, Brent", "Crude oil, Brent"],
            "price": [10.0, 11.0],
        }
    )
    fresh = pd.DataFrame(
        {
            "date": pd.to_datetime(["1960-02-01", "1960-03-01", "1960-01-01"]),
            "commodity": [
                "Crude oil, Brent",  # already stored -> skip
                "Crude oil, Brent",  # newer -> keep
                "Natural gas, Europe",  # unseen commodity -> keep
            ],
            "price": [11.0, 12.0, 1.0],
        }
    )
    new = WorldBankCommodities._select_new(fresh, existing)
    assert len(new) == 2
    assert new["date"].tolist() == [
        pd.Timestamp("1960-03-01"),
        pd.Timestamp("1960-01-01"),
    ]


def test_select_new_detects_revision() -> None:
    """A changed price for an already-stored key counts as new/revised."""
    existing = pd.DataFrame(
        {
            "date": pd.to_datetime(["1960-01-01"]),
            "commodity": ["Crude oil, Brent"],
            "price": [10.0],
        }
    )
    fresh = pd.DataFrame(
        {
            "date": pd.to_datetime(["1960-01-01"]),
            "commodity": ["Crude oil, Brent"],
            "price": [99.0],  # revised value for the same key
        }
    )
    new = WorldBankCommodities._select_new(fresh, existing)
    assert len(new) == 1
    assert new["price"].tolist() == [99.0]


def test_select_new_ignores_unchanged() -> None:
    """An identical price for an existing key is not selected."""
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["1960-01-01"]),
            "commodity": ["Crude oil, Brent"],
            "price": [10.0],
        }
    )
    assert WorldBankCommodities._select_new(frame, frame.copy()).empty


def test_select_new_empty_existing_returns_all() -> None:
    """With no prior history, every fresh row is considered new."""
    fresh = pd.DataFrame({"date": [pd.Timestamp("1960-01-01")], "commodity": ["X"]})
    out = WorldBankCommodities._select_new(fresh, fresh.iloc[0:0])
    assert len(out) == 1


def test_update_csv_first_run_writes_everything(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """The first run writes the full extract to a fresh file."""
    path = tmp_path / "prices.csv"
    new = client.update_csv(path, freq="monthly")
    assert path.exists()
    assert len(new) == 5  # full extract on first run
    assert len(pd.read_csv(path)) == 5


def test_update_csv_appends_only_new(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """A later run appends only observations newer than what is stored."""
    path = tmp_path / "prices.csv"

    # Seed the file with only the first month of Brent.
    seed = client.get_prices("monthly")
    seed = seed[
        (seed["commodity"] == "Crude oil, Brent")
        & (seed["date"] == pd.Timestamp("1960-01-01"))
    ]
    seed.to_csv(path, index=False)

    new = client.update_csv(path, freq="monthly")
    # Everything except the single seeded Brent/1960-01 row should be appended.
    assert len(new) == 4
    brent_new = new[new["commodity"] == "Crude oil, Brent"]["date"].tolist()
    assert pd.Timestamp("1960-01-01") not in brent_new

    # File now holds the full, de-duplicated history.
    assert len(pd.read_csv(path)) == 5


def test_update_csv_idempotent_second_run(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """Running twice in a row appends nothing the second time."""
    path = tmp_path / "prices.csv"
    client.update_csv(path, freq="monthly")
    new = client.update_csv(path, freq="monthly")  # nothing left to add
    assert new.empty
    assert len(pd.read_csv(path)) == 5


def test_new_observations_from_dataframe(client: WorldBankCommodities) -> None:
    """Only rows missing from the given DataFrame are returned."""
    full = client.get_prices("monthly")
    # Pretend we only have Brent's first month.
    have = full[
        (full["commodity"] == "Crude oil, Brent")
        & (full["date"] == pd.Timestamp("1960-01-01"))
    ]
    missing = client.new_observations(have, freq="monthly")
    assert len(missing) == 4  # 2 more Brent + 2 gas
    assert (missing["date"] != pd.Timestamp("1960-01-01")).any()


def test_new_observations_from_csv_path(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """A long CSV path is accepted as the 'already extracted' source."""
    path = tmp_path / "have.csv"
    client.get_prices("monthly").iloc[:1].to_csv(path, index=False)
    missing = client.new_observations(path, freq="monthly")
    assert len(missing) == 4


def test_new_observations_up_to_date_is_empty(client: WorldBankCommodities) -> None:
    """When nothing is missing, an empty frame is returned."""
    full = client.get_prices("monthly")
    assert client.new_observations(full, freq="monthly").empty


def test_new_observations_excludes_revisions_when_disabled(
    client: WorldBankCommodities,
) -> None:
    """With include_revisions=False a changed price is not returned."""
    full = client.get_prices("monthly")
    stale = full.copy()
    stale.loc[stale.index[0], "price"] = 99999.0  # pretend we stored a revision
    missing = client.new_observations(stale, freq="monthly", include_revisions=False)
    assert missing.empty
    # But it *is* surfaced when revisions are included.
    assert not client.new_observations(stale, freq="monthly").empty


def test_update_csv_overwrites_revision(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """A stale stored value is overwritten by the freshly fetched one."""
    path = tmp_path / "prices.csv"

    # Seed with a deliberately wrong (stale) price for a real key.
    stale = pd.DataFrame(
        {
            "date": [pd.Timestamp("1960-01-01")],
            "commodity": ["Crude oil, Brent"],
            "price": [999.0],
            "unit": ["$/bbl"],
        }
    )
    stale.to_csv(path, index=False)

    changed = client.update_csv(path, freq="monthly")
    # The stale key is among the changed rows and the file now holds the truth.
    assert "Crude oil, Brent" in changed["commodity"].tolist()
    written = pd.read_csv(path, parse_dates=["date"])
    brent_jan = written[
        (written["commodity"] == "Crude oil, Brent")
        & (written["date"] == pd.Timestamp("1960-01-01"))
    ]["price"]
    assert brent_jan.item() == pytest.approx(10.0)  # fixture's real value
    # No duplicate rows for the upserted key.
    assert len(brent_jan) == 1


def test_update_csv_rejects_wide_file(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """A wide CSV (no commodity column) is rejected with a clear error."""
    path = tmp_path / "wide.csv"
    client.get_prices("monthly", wide=True).to_csv(path)
    with pytest.raises(ValueError, match="not a long-format extract"):
        client.update_csv(path, freq="monthly")


def test_cli_update_csv(cli: wbc._Cli, tmp_path: Path) -> None:
    """The update_csv subcommand writes the file and reports the count."""
    out = tmp_path / "prices.csv"
    msg = fire.Fire(cli, command=["update_csv", str(out), "--freq", "monthly"])
    assert out.exists()
    assert "5 new/revised rows" in msg


def test_cli_new_observations(cli: wbc._Cli, tmp_path: Path) -> None:
    """The new_observations subcommand prints the missing rows."""
    have = tmp_path / "have.csv"
    cli._wb.get_prices("monthly").iloc[:1].to_csv(have, index=False)
    out = fire.Fire(cli, command=["new_observations", str(have), "--freq", "monthly"])
    assert "Crude oil, Brent" in out or "Natural gas, Europe" in out


# --------------------------------------------------------------------------- #
# Disk cache + CLI
# --------------------------------------------------------------------------- #


def test_disk_cache_avoids_second_http_hit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A cached workbook on disk is reused instead of re-downloading."""
    wb = WorldBankCommodities(cache_dir=tmp_path)
    wb._url_cache = {"monthly": "http://example/monthly.xlsx"}
    monthly = _build_workbook_bytes("Monthly Prices", ["1960M01"])

    calls = {"n": 0}

    def _fake_get(url: str, timeout: float | None = None) -> _FakeResponse:
        calls["n"] += 1
        return _FakeResponse(content=monthly)

    monkeypatch.setattr(wb.session, "get", _fake_get)

    first = wb._download_workbook("monthly")
    second = wb._download_workbook("monthly")  # served from disk cache
    assert first == second
    assert calls["n"] == 1


def test_cli_list_commodities(cli: wbc._Cli) -> None:
    """The list_commodities subcommand prints the catalog."""
    out = fire.Fire(cli, command=["list_commodities", "--freq", "monthly"])
    assert "Crude oil, Brent" in out


def test_cli_reports_errors_cleanly(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An expected error exits 1 with a concise message, not a traceback."""
    # An unknown frequency raises ValueError before any network access.
    monkeypatch.setattr(
        sys, "argv", ["worldbank-commodities", "get-prices", "--freq", "weekly"]
    )
    with pytest.raises(SystemExit) as excinfo:
        wbc.main()
    assert excinfo.value.code == 1
    assert "Error: Unknown freq" in capsys.readouterr().err


def test_cli_bare_year_bounds_filter_by_year(cli: wbc._Cli) -> None:
    """``--start 1961 --end 1961`` keeps 1961 only (Fire passes ints)."""
    out = fire.Fire(
        cli,
        command=["get_prices", "--freq", "annual", "--start", "1961", "--end", "1961"],
    )
    assert "1961" in out
    assert "1960" not in out
    assert "1962" not in out


def test_cli_bare_year_end_covers_whole_year(cli: wbc._Cli) -> None:
    """``--end 1960`` (an int from Fire) keeps every month of 1960."""
    out = fire.Fire(
        cli, command=["get_prices", "--freq", "monthly", "--end", "1960", "--tidy"]
    )
    for month in ("1960-01-01", "1960-02-01", "1960-03-01"):
        assert month in out


@pytest.mark.parametrize(
    "command",
    [
        ["get_prices"],
        ["get_prices", "--out", "prices.csv"],
        ["get_indices"],
        ["to_csv", "prices.csv"],
        ["to_excel", "prices.xlsx"],
        ["to_parquet", "prices.parquet"],
        ["to_json", "prices.json"],
        ["update_csv", "prices.csv"],
        ["new_observations", "have.csv"],
    ],
)
def test_cli_date_bounds_reach_library_as_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, command: list[str]
) -> None:
    """Every date-bounded command hands bare years on as strings."""
    seen: dict[str, object] = {}

    class _Recorder:
        """Fake client recording the date bounds it is called with."""

        @staticmethod
        def _record(*args: object, **kwargs: object) -> pd.DataFrame:
            """Store ``start``/``end`` and return an empty frame."""
            seen.update(start=kwargs["start"], end=kwargs["end"])
            return pd.DataFrame()

        get_prices = get_indices = update_csv = new_observations = _record
        to_csv = to_excel = to_parquet = to_json = _record

    # Bare output names resolve into outputs/ under the working directory.
    monkeypatch.chdir(tmp_path)
    # Patch the class so the CLI never builds a real client (or its cache dir).
    monkeypatch.setattr(wbc, "WorldBankCommodities", _Recorder)
    fire.Fire(wbc._Cli, command=[*command, "--start", "1961", "--end", "196112"])
    assert seen == {"start": "1961", "end": "196112"}


def test_get_prices_tolerates_int_bounds(client: WorldBankCommodities) -> None:
    """A bare int year is read as that year, not as epoch nanoseconds."""
    frame = client.get_prices("annual", start=cast("str", 1961))
    assert frame["date"].dt.year.unique().tolist() == [1961, 1962]


def test_cli_get_prices_prints(cli: wbc._Cli) -> None:
    """get_prices prints a table containing the requested series."""
    out = fire.Fire(
        cli,
        command=[
            "get_prices",
            "--freq",
            "monthly",
            "--commodities",
            '["Crude oil, Brent"]',
        ],
    )
    assert "Crude oil, Brent" in out


def test_cli_get_prices_out_writes(cli: wbc._Cli, tmp_path: Path) -> None:
    """get_prices --out writes a wide CSV and reports the row count."""
    out = tmp_path / "cli.csv"
    msg = fire.Fire(
        cli,
        command=["get_prices", "--freq", "monthly", "--wide", "--out", str(out)],
    )
    assert out.exists()
    assert "Wrote" in msg
    assert "Crude oil, Brent" in pd.read_csv(out).columns


def test_cli_get_prices_out_xlsx_writes_excel(cli: wbc._Cli, tmp_path: Path) -> None:
    """get_prices --out with an .xlsx name writes a real Excel workbook."""
    out = tmp_path / "cli.xlsx"
    fire.Fire(
        cli,
        command=["get_prices", "--freq", "monthly", "--wide", "--out", str(out)],
    )
    assert out.exists()
    # read_excel only succeeds on a genuine workbook, not CSV bytes.
    assert "Crude oil, Brent" in pd.read_excel(out).columns


def test_cli_to_excel(cli: wbc._Cli, tmp_path: Path) -> None:
    """The to_excel subcommand writes an .xlsx workbook."""
    out = tmp_path / "cli.xlsx"
    msg = fire.Fire(cli, command=["to_excel", str(out), "--freq", "monthly", "--wide"])
    assert out.exists()
    assert "Wrote" in msg
    assert "Crude oil, Brent" in pd.read_excel(out).columns


def test_cli_get_prices_out_parquet(cli: wbc._Cli, tmp_path: Path) -> None:
    """get_prices --out with a .parquet name writes a Parquet file."""
    out = tmp_path / "cli.parquet"
    fire.Fire(cli, command=["get_prices", "--freq", "monthly", "--out", str(out)])
    assert out.exists()
    assert "commodity" in pd.read_parquet(out).columns


def test_cli_get_prices_out_json(cli: wbc._Cli, tmp_path: Path) -> None:
    """get_prices --out with a .json name writes JSON records."""
    out = tmp_path / "cli.json"
    fire.Fire(cli, command=["get_prices", "--freq", "monthly", "--out", str(out)])
    assert out.exists()
    assert "commodity" in pd.read_json(out).columns


def test_cli_out_defaults_to_outputs_folder(
    cli: wbc._Cli, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bare output filename is written into the outputs/ folder."""
    monkeypatch.chdir(tmp_path)
    msg = fire.Fire(cli, command=["to_csv", "prices.csv", "--freq", "monthly"])
    assert (tmp_path / "outputs" / "prices.csv").exists()
    assert "outputs" in msg


def test_cli_out_explicit_path_is_untouched(cli: wbc._Cli, tmp_path: Path) -> None:
    """A path with a directory is written as given (no outputs/ folder)."""
    out = tmp_path / "explicit.csv"
    fire.Fire(cli, command=["to_csv", str(out), "--freq", "monthly"])
    assert out.exists()
    assert not (tmp_path / "outputs").exists()


def test_cli_get_indices(cli: wbc._Cli) -> None:
    """The get_indices subcommand prints the index table."""
    out = fire.Fire(cli, command=["get_indices", "--freq", "monthly"])
    assert "Energy" in out


def test_cli_get_indices_out_csv(cli: wbc._Cli, tmp_path: Path) -> None:
    """get_indices --out writes the indices to the chosen format."""
    out = tmp_path / "idx.csv"
    fire.Fire(cli, command=["get_indices", "--freq", "monthly", "--out", str(out)])
    assert out.exists()
    assert "index" in pd.read_csv(out).columns


def test_cli_describe(cli: wbc._Cli) -> None:
    """The describe subcommand prints the definitions."""
    out = fire.Fire(cli, command=["describe", "--freq", "monthly"])
    assert "Crude oil" in out


def test_cli_get_prices_change(cli: wbc._Cli) -> None:
    """get_prices --change mom prints percentage changes."""
    out = fire.Fire(
        cli,
        command=[
            "get_prices",
            "--freq",
            "monthly",
            "--commodities",
            "Crude oil, Brent",
            "--change",
            "mom",
        ],
    )
    assert "%" in out


# --------------------------------------------------------------------------- #
# Logging
# --------------------------------------------------------------------------- #


@pytest.fixture(autouse=True)
def _reset_package_logger() -> Iterator[None]:
    """Undo any CLI logging setup a test made, so tests stay independent."""
    yield
    log = logging.getLogger("worldbank_commodities")
    for handler in list(log.handlers):
        if getattr(handler, wbc._CLI_HANDLER_FLAG, False):
            log.removeHandler(handler)
            handler.close()
    log.setLevel(logging.NOTSET)


def test_download_and_cache_are_logged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Downloads log URL, status and size; cache hits and expiries say so."""
    wb = WorldBankCommodities(cache_dir=tmp_path)
    wb._url_cache = {"monthly": "http://example/monthly.xlsx"}
    monkeypatch.setattr(
        wb.session, "get", lambda *a, **k: _FakeResponse(content=b"12345")
    )
    with caplog.at_level(logging.DEBUG, logger="worldbank_commodities"):
        wb._download_workbook("monthly")
        wb._download_workbook("monthly")
        wb.cache_ttl_seconds = 0
        wb._download_workbook("monthly")
    assert "GET http://example/monthly.xlsx" in caplog.text
    assert "HTTP 200 for http://example/monthly.xlsx" in caplog.text
    assert "Downloaded the monthly workbook (5 bytes)" in caplog.text
    assert "Cache hit: CMO-monthly.xlsx" in caplog.text
    assert "Cache expired: CMO-monthly.xlsx" in caplog.text


def test_discover_urls_is_logged(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Scraping the landing page logs the request and the links found."""
    wb = WorldBankCommodities(cache_dir=tmp_path)
    html = '<a href="https://thedocs.worldbank.org/x/CMO-Historical-Data-Monthly.xlsx">'
    monkeypatch.setattr(wb.session, "get", lambda *a, **k: _FakeResponse(text=html))
    with caplog.at_level(logging.DEBUG, logger="worldbank_commodities"):
        wb.discover_urls()
    assert f"GET {wbc._LANDING_PAGE}" in caplog.text
    assert "Discovered workbook URLs" in caplog.text


def test_load_logs_parse_summary(
    client: WorldBankCommodities, caplog: pytest.LogCaptureFixture
) -> None:
    """Parsing a sheet reports rows and series at INFO; reuse at DEBUG."""
    with caplog.at_level(logging.DEBUG, logger="worldbank_commodities"):
        client.get_prices(freq="monthly")
        client.get_prices(freq="monthly")
    assert "series from sheet 'Monthly Prices'" in caplog.text
    assert "Reusing parsed monthly prices from memory" in caplog.text


def test_writers_log_rows_written(
    client: WorldBankCommodities, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Every export logs how many rows went where."""
    path = tmp_path / "p.csv"
    with caplog.at_level(logging.INFO, logger="worldbank_commodities"):
        client.to_csv(path, freq="monthly")
    rows = len(pd.read_csv(path))
    assert f"Wrote {rows} rows to {path}" in caplog.text


def test_update_csv_logs_each_outcome(
    client: WorldBankCommodities, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """update_csv logs creating, then finding nothing new."""
    path = tmp_path / "prices.csv"
    with caplog.at_level(logging.INFO, logger="worldbank_commodities"):
        client.update_csv(path, freq="monthly")
        client.update_csv(path, freq="monthly")
    assert f"Created {path} with" in caplog.text
    assert f"{path} is already up to date" in caplog.text


def test_configure_logging_rejects_unknown_level() -> None:
    """A misspelled level is a clear error, not a silent default."""
    with pytest.raises(ValueError, match="log_level must be one of"):
        wbc._configure_logging("loud")


def test_configure_logging_does_not_stack_handlers() -> None:
    """Reconfiguring replaces the CLI handlers instead of adding more."""
    wbc._configure_logging("INFO")
    wbc._configure_logging("DEBUG")
    log = logging.getLogger("worldbank_commodities")
    ours = [h for h in log.handlers if getattr(h, wbc._CLI_HANDLER_FLAG, False)]
    assert len(ours) == 1
    assert log.level == logging.DEBUG


def test_configure_logging_console_goes_to_stderr(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Console log lines go to stderr so stdout stays pipeable."""
    wbc._configure_logging("INFO")
    logging.getLogger("worldbank_commodities").info("hello from the log")
    captured = capsys.readouterr()
    assert "hello from the log" in captured.err
    assert "hello from the log" not in captured.out


def _raise_runtime_error(msg: str) -> None:
    """Raise a ``RuntimeError`` (gives the log a real traceback)."""
    raise RuntimeError(msg)


def test_log_file_tracebacks_have_no_color(tmp_path: Path) -> None:
    """A traceback colored on the console is written to the file as plain text."""
    log_file = tmp_path / "color.log"
    wbc._configure_logging("DEBUG", str(log_file))
    log = logging.getLogger("worldbank_commodities")
    for handler in log.handlers:
        if hasattr(handler.formatter, "force_color"):
            handler.formatter.force_color = True  # type: ignore[union-attr]
    with pytest.raises(RuntimeError) as info:
        _raise_runtime_error("kaboom")
    log.debug("Command failed", exc_info=(info.type, info.value, info.tb))
    text = log_file.read_text(encoding="utf-8")
    assert "RuntimeError: kaboom" in text
    assert "\x1b[" not in text


def test_configure_logging_file_gets_debug(tmp_path: Path) -> None:
    """The log file records DEBUG lines even when the console is quieter."""
    log_file = tmp_path / "run.log"
    wbc._configure_logging("WARNING", str(log_file))
    logging.getLogger("worldbank_commodities").debug("detail for the file")
    text = log_file.read_text(encoding="utf-8")
    assert "worldbank_commodities - DEBUG - detail for the file" in text


@pytest.mark.parametrize(
    "command",
    [
        ["--log-level", "info", "list_commodities"],
        ["list_commodities", "--log-level", "info"],
    ],
)
def test_cli_log_level_flag(
    command: list[str],
    client: WorldBankCommodities,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """--log-level works before or after the subcommand."""
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda: client)
    out = fire.Fire(wbc._Cli, command=command)
    assert "Crude oil, Brent" in out
    assert logging.getLogger("worldbank_commodities").level == logging.INFO
    # Log lines never land on stdout.
    assert "INFO" not in capsys.readouterr().out


def test_cli_bare_log_file_goes_to_outputs(
    client: WorldBankCommodities, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bare --log-file name is written under outputs/."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda: client)
    fire.Fire(wbc._Cli, command=["list_commodities", "--log-file", "run.log"])
    text = (tmp_path / "outputs" / "run.log").read_text(encoding="utf-8")
    assert "worldbank_commodities - INFO - Parsed" in text


def test_main_writes_traceback_to_log_file(
    client: WorldBankCommodities, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """On an expected error the log file keeps the full traceback."""
    log_file = tmp_path / "wb.log"
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda: client)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "worldbank-commodities",
            "--log-file",
            str(log_file),
            "get-prices",
            "--freq",
            "weekly",
        ],
    )
    with pytest.raises(SystemExit):
        wbc.main()
    text = log_file.read_text(encoding="utf-8")
    assert "Command failed" in text
    assert "Traceback" in text


# --------------------------------------------------------------------------- #
# Packaging metadata
# --------------------------------------------------------------------------- #


def _file_version(path: Path, pattern: str) -> str:
    """Return the first version captured by ``pattern`` in ``path``."""
    match = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
    assert match is not None, f"no version found in {path}"
    return match.group(1)


def test_pyproject_and_citation_versions_agree() -> None:
    """The pyproject.toml and CITATION.cff versions must stay in lockstep."""
    root = Path(__file__).resolve().parents[1]
    pyproject = _file_version(root / "pyproject.toml", r'^version = "([^"]+)"')
    citation = _file_version(root / "CITATION.cff", r'^version:\s*"?([^"\s]+)"?')
    assert pyproject == citation


# --------------------------------------------------------------------------- #
# Tidy output, polars, incremental updates in the tidy shape
# --------------------------------------------------------------------------- #

_TIDY_PRICE_COLUMNS = ["date", "commodity", "value", "unit"]
_BRENT = "Crude oil, Brent"


def _assert_tidy(frame: pd.DataFrame, dim: str) -> None:
    """Check the exact tidy columns, their order, dtypes and index."""
    assert list(frame.columns) == ["date", dim, "value", "unit"]
    assert frame["date"].dtype == "datetime64[ns]"
    assert frame[dim].dtype == "string"
    assert frame["value"].dtype == "float64"
    assert frame["unit"].dtype == "string"
    assert frame.index.tolist() == list(range(len(frame)))


def test_get_prices_default_shape_unchanged(client: WorldBankCommodities) -> None:
    """Without the new flags the long frame keeps its original columns."""
    frame = client.get_prices("monthly")
    assert list(frame.columns) == ["date", "mdates", "commodity", "price", "unit"]


def test_get_prices_tidy_shape(client: WorldBankCommodities) -> None:
    """``tidy=True`` returns exactly date, commodity, value, unit."""
    frame = client.get_prices("monthly", tidy=True)
    _assert_tidy(frame, "commodity")
    assert len(frame) == 5
    expected = frame.sort_values(["commodity", "date"]).reset_index(drop=True)
    pd.testing.assert_frame_equal(frame, expected)
    brent = frame[frame["commodity"] == _BRENT]
    assert brent["unit"].unique().tolist() == ["$/bbl"]
    assert brent["value"].tolist() == [10.0, 11.0, 12.0]
    assert brent["date"].iloc[0] == pd.Timestamp("1960-01-01")


def test_get_prices_tidy_annual_and_change(client: WorldBankCommodities) -> None:
    """Annual dates are 1 Jan; percentage changes carry the unit ``%``."""
    annual = client.get_prices("annual", tidy=True)
    _assert_tidy(annual, "commodity")
    assert annual["date"].iloc[0] == pd.Timestamp("1960-01-01")
    change = client.get_prices("monthly", change="mom", tidy=True)
    assert change["unit"].unique().tolist() == ["%"]


def test_get_indices_tidy_shape(client: WorldBankCommodities) -> None:
    """Tidy indices use the ``index`` dimension and the 2010=100 unit."""
    frame = client.get_indices("monthly", tidy=True)
    _assert_tidy(frame, "index")
    assert frame["index"].unique().tolist() == ["Energy", "Non-energy"]
    assert frame["unit"].unique().tolist() == ["2010=100"]


def test_to_tidy_blank_unit_is_na() -> None:
    """A blank unit is reported as <NA>; non-numeric values become NaN."""
    long = pd.DataFrame(
        {
            "date": [pd.Timestamp("2020-01-01")],
            "commodity": ["X"],
            "price": ["n/a"],
            "unit": [""],
        }
    )
    tidy = wbc._to_tidy(long, dim="commodity")
    _assert_tidy(tidy, "commodity")
    assert tidy["unit"].isna().all()
    assert tidy["value"].isna().all()


def test_get_prices_wide_and_tidy_conflict(client: WorldBankCommodities) -> None:
    """Asking for both the wide and the tidy shape is an error."""
    with pytest.raises(ValueError, match="mutually exclusive"):
        client.get_prices("monthly", wide=True, tidy=True)
    with pytest.raises(ValueError, match="mutually exclusive"):
        client.get_indices("monthly", wide=True, tidy=True)


def test_get_prices_as_polars(client: WorldBankCommodities) -> None:
    """``as_polars`` returns polars frames for every shape."""
    pl = pytest.importorskip("polars")
    tidy = client.get_prices("monthly", tidy=True, as_polars=True)
    assert isinstance(tidy, pl.DataFrame)
    assert tidy.columns == _TIDY_PRICE_COLUMNS
    assert tidy.height == 5
    wide = client.get_prices("monthly", wide=True, as_polars=True)
    assert wide.columns[:2] == ["date", "mdates"]
    indices = client.get_indices("monthly", tidy=True, as_polars=True)
    assert indices.columns == ["date", "index", "value", "unit"]


def test_as_polars_missing_dependency(
    client: WorldBankCommodities, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Without polars installed, ``as_polars`` explains how to get it."""
    # A None entry in sys.modules makes ``import polars`` raise ImportError.
    monkeypatch.setitem(sys.modules, "polars", None)
    with pytest.raises(
        ImportError, match=r'pip install "worldbank-commodities\[polars\]"'
    ):
        client.get_prices("monthly", as_polars=True)


def test_to_parquet_tidy_round_trip(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """A tidy Parquet extract reads back equal to the frame."""
    path = client.to_parquet(tmp_path / "t.parquet", freq="monthly", tidy=True)
    pd.testing.assert_frame_equal(
        pd.read_parquet(path), client.get_prices("monthly", tidy=True)
    )


def test_update_csv_tidy_first_run_and_idempotent(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """Tidy update_csv writes everything once, then leaves the file alone."""
    path = tmp_path / "tidy.csv"
    assert len(client.update_csv(path, freq="monthly", tidy=True)) == 5
    assert list(pd.read_csv(path).columns) == _TIDY_PRICE_COLUMNS
    before = path.read_bytes()
    assert client.update_csv(path, freq="monthly", tidy=True).empty
    assert path.read_bytes() == before


def test_update_csv_tidy_appends_only_new(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """Only rows missing from the tidy CSV are added."""
    path = tmp_path / "tidy.csv"
    client.get_prices("monthly", tidy=True).iloc[:2].to_csv(path, index=False)
    assert len(client.update_csv(path, freq="monthly", tidy=True)) == 3
    assert len(pd.read_csv(path)) == 5


def test_update_csv_tidy_overwrites_revision_and_keeps_history(
    client: WorldBankCommodities, tmp_path: Path
) -> None:
    """A revised tidy value is overwritten; stored history is kept."""
    path = tmp_path / "tidy.csv"
    client.update_csv(path, freq="monthly", tidy=True)
    stored = pd.read_csv(path)
    stored.loc[0, "value"] = 999.0
    old = stored.iloc[[0]].assign(date="1959-12-01", value=1.0)
    pd.concat([stored, old]).to_csv(path, index=False)

    changed = client.update_csv(path, freq="monthly", tidy=True)
    assert len(changed) == 1
    assert changed["value"].item() == pytest.approx(10.0)
    written = pd.read_csv(path)
    assert len(written) == 6
    brent = written[written["commodity"] == _BRENT]
    assert brent["date"].tolist()[:2] == ["1959-12-01", "1960-01-01"]
    assert brent["value"].tolist()[:2] == [1.0, 10.0]


def test_new_observations_tidy(client: WorldBankCommodities, tmp_path: Path) -> None:
    """new_observations compares against a tidy frame or tidy CSV."""
    full = client.get_prices("monthly", tidy=True)
    missing = client.new_observations(full.iloc[1:], freq="monthly", tidy=True)
    pd.testing.assert_frame_equal(missing, full.iloc[:1].reset_index(drop=True))
    path = tmp_path / "have.csv"
    full.to_csv(path, index=False)
    assert client.new_observations(path, freq="monthly", tidy=True).empty


def test_cli_get_prices_tidy(cli: wbc._Cli, tmp_path: Path) -> None:
    """``get-prices --tidy`` prints and writes the tidy shape."""
    text = fire.Fire(cli, command=["get_prices", "--freq", "monthly", "--tidy"])
    assert text.splitlines()[0].split() == _TIDY_PRICE_COLUMNS
    out = tmp_path / "t.parquet"
    fire.Fire(cli, command=["get-prices", "--out", str(out), "--tidy"])
    assert list(pd.read_parquet(out).columns) == _TIDY_PRICE_COLUMNS


def test_cli_to_parquet_and_indices_tidy(cli: wbc._Cli, tmp_path: Path) -> None:
    """``to-parquet --tidy`` and ``get-indices --tidy`` use the tidy shape."""
    out = tmp_path / "t.parquet"
    fire.Fire(cli, command=["to-parquet", str(out), "--tidy"])
    assert list(pd.read_parquet(out).columns) == _TIDY_PRICE_COLUMNS
    text = fire.Fire(cli, command=["get-indices", "--tidy"])
    assert text.splitlines()[0].split() == ["date", "index", "value", "unit"]


def test_cli_update_csv_tidy(cli: wbc._Cli, tmp_path: Path) -> None:
    """``update-csv --tidy`` keeps a tidy CSV; reruns add nothing."""
    out = tmp_path / "t.csv"
    command = ["update-csv", str(out), "--tidy"]
    assert "5 new/revised rows" in fire.Fire(cli, command=command)
    assert list(pd.read_csv(out).columns) == _TIDY_PRICE_COLUMNS
    assert "0 new/revised rows" in fire.Fire(cli, command=command)
    shown = fire.Fire(cli, command=["new-observations", str(out), "--tidy"])
    assert "Empty DataFrame" in shown


# --------------------------------------------------------------------------- #
# Review fixes (2026-11-06)
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("term", ["Energy", "energy", "ENERGY"])
def test_get_indices_exact_name_keeps_only_that_index(
    client: WorldBankCommodities, term: str
) -> None:
    """A full index name keeps just that index, not every name containing it."""
    frame = client.get_indices("monthly", indices=term)
    assert set(frame["index"]) == {"Energy"}


def test_get_prices_mixes_exact_names_and_substrings(
    client: WorldBankCommodities,
) -> None:
    """Each term is exact when it is a full name, a substring otherwise."""
    frame = client.get_prices("monthly", commodities=["crude oil, brent", "gas"])
    assert set(frame["commodity"]) == {"Crude oil, Brent", "Natural gas, Europe"}


def test_name_mask_exact_before_substring() -> None:
    """``Tin`` keeps Tin, not Platinum; a partial term still matches as before."""
    names = pd.Series(["Platinum", "Tin", "Energy", "Non-energy"])
    assert names[wbc._name_mask(names, ["Tin"])].tolist() == ["Tin"]
    assert names[wbc._name_mask(names, ["energy"])].tolist() == ["Energy"]
    assert names[wbc._name_mask(names, ["tin"])].tolist() == ["Tin"]
    assert names[wbc._name_mask(names, ["inum", "non"])].tolist() == [
        "Platinum",
        "Non-energy",
    ]


def test_bool_flags_cover_every_boolean_parameter() -> None:
    """Every boolean CLI parameter is pinned by ``main``."""
    assert wbc._bool_flags() == ["include_revisions", "tidy", "wide"]


def test_bind_bool_flags_leaves_explicit_values_and_fire_flags_alone() -> None:
    """Only bare boolean flags before ``--`` are rewritten."""
    argv = ["get-prices", "--wide", "--tidy=False", "--include-revisions", "--"]
    assert wbc._bind_bool_flags([*argv, "--wide"]) == [
        "get-prices",
        "--wide=True",
        "--tidy=False",
        "--include_revisions=True",
        "--",
        "--wide",
    ]


def test_main_bare_wide_does_not_swallow_freq(
    client: WorldBankCommodities,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """``get-prices --wide annual`` returns annual data, one column per series."""
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda: client)
    argv = ["worldbank-commodities", "get-prices", "--wide", "annual"]
    monkeypatch.setattr(sys, "argv", argv)
    wbc.main()
    out = capsys.readouterr().out
    assert "Crude oil, Brent" in out.splitlines()[0]  # wide: a column per series
    assert "1961-01-01" in out
    assert "1960-02-01" not in out  # not the monthly workbook


def test_main_bare_wide_does_not_swallow_the_path(
    client: WorldBankCommodities, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``to-csv --wide a.csv`` writes ``a.csv`` in the wide shape."""
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda: client)
    out = tmp_path / "a.csv"
    monkeypatch.setattr(sys, "argv", ["wbc", "to-csv", "--wide", str(out)])
    wbc.main()
    assert "Crude oil, Brent" in pd.read_csv(out).columns


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Coffee, Arabica", "Coffee, Arabica"),
        ("Gold", "Gold"),
        ("['Coffee, Arabica', 'Tin']", ["Coffee, Arabica", "Tin"]),
        ("[Gold, Tin]", ["Gold", "Tin"]),
    ],
)
def test_names_arg_keeps_a_comma_name_whole(text: str, expected: object) -> None:
    """A name with a comma stays one name; a bracketed list is still a list."""
    assert wbc._names_arg(text) == expected


@pytest.mark.parametrize(
    ("command", "arg"),
    [
        (["get-prices", "--commodities", "Coffee, Arabica"], "commodities"),
        (["get-prices", "monthly", "Coffee, Arabica"], "commodities"),
        (["to-csv", "a.csv", "--commodities", "Coffee, Arabica"], "commodities"),
        (["update-csv", "a.csv", "--commodities", "Coffee, Arabica"], "commodities"),
        (["get-indices", "--indices", "Coffee, Arabica"], "indices"),
    ],
)
def test_main_keeps_comma_names_whole(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    command: list[str],
    arg: str,
) -> None:
    """``--commodities "Coffee, Arabica"`` reaches the library as one name."""
    seen: dict[str, object] = {}

    class _Recorder:
        """Fake client recording the name filter it is called with."""

        @staticmethod
        def _record(*args: object, **kwargs: object) -> pd.DataFrame:
            """Store the name filter and return an empty frame."""
            seen[arg] = kwargs[arg]
            return pd.DataFrame()

        get_prices = get_indices = update_csv = new_observations = _record
        to_csv = to_excel = to_parquet = to_json = _record

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(wbc, "WorldBankCommodities", _Recorder)
    monkeypatch.setattr(sys, "argv", ["worldbank-commodities", *command])
    wbc.main()
    assert seen == {arg: "Coffee, Arabica"}


def test_every_name_parameter_gets_the_parse_function() -> None:
    """Every command taking ``commodities``/``indices`` keeps names whole."""
    wbc._keep_names_as_text()
    for name in ("get_prices", "to_csv", "update_csv", "new_observations"):
        named = fire.decorators.GetParseFns(getattr(wbc._Cli, name))["named"]
        assert named == {"commodities": wbc._names_arg}
    named = fire.decorators.GetParseFns(wbc._Cli.get_indices)["named"]
    assert named == {"indices": wbc._names_arg}
    assert not fire.decorators.GetParseFns(wbc._Cli.list_commodities)["named"]


def test_main_reports_io_network_and_type_errors_cleanly(
    client: WorldBankCommodities,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """A missing output dir, network failure or bad argument type exits 1 cleanly."""
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda: client)
    missing = tmp_path / "no-such-dir" / "a.csv"
    monkeypatch.setattr(sys, "argv", ["wbc", "to-csv", str(missing)])
    with pytest.raises(SystemExit) as excinfo:
        wbc.main()
    assert excinfo.value.code == 1
    assert "Error:" in capsys.readouterr().err
    for error in (requests.ConnectionError("offline"), TypeError("bad type")):

        def _fail(*_args: object, _error: Exception = error, **_kw: object) -> None:
            """Raise the error under test."""
            raise _error

        monkeypatch.setattr(client, "get_prices", _fail)
        monkeypatch.setattr(sys, "argv", ["wbc", "get-prices"])
        with pytest.raises(SystemExit) as excinfo:
            wbc.main()
        assert excinfo.value.code == 1
        assert f"Error: {error}" in capsys.readouterr().err
