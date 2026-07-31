"""Unit tests for :mod:`worldbank_commodities`.

The tests never touch the network: a synthetic in-memory workbook that mimics
the real Pink Sheet layout is built once and fed to the client either by
monkeypatching :meth:`WorldBankCommodities._download_workbook` or by stubbing
the ``requests.Session`` used for HTTP.
"""

from __future__ import annotations

import io

import pandas as pd
import pytest

import worldbank_commodities as wbc
from worldbank_commodities import Commodity, WorldBankCommodities

# --------------------------------------------------------------------------- #
# Fixtures / helpers
# --------------------------------------------------------------------------- #

# Column layout of the fake sheet: (commodity name, unit).
_FAKE_COLUMNS = [
    ("Crude oil, Brent", "($/bbl)"),
    ("Natural gas, Europe", "($/mmbtu)"),
]


def _build_workbook_bytes(sheet_name: str, periods: list[str]) -> bytes:
    """Build a minimal Pink-Sheet-shaped workbook and return its bytes.

    The layout intentionally reproduces the awkward parts of the real file:
    several title rows, a commodity-name row, a units row, then the data. A
    couple of cells use the World Bank "not available" ellipsis token so the
    NA-handling path is exercised.

    Args:
        sheet_name: Worksheet name the client expects for this frequency.
        periods: First-column period labels (e.g. ``["1960M01", ...]``).

    Returns:
        The ``.xlsx`` file contents as bytes.
    """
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

    raw = pd.DataFrame(rows)
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        raw.to_excel(writer, sheet_name=sheet_name, header=False, index=False)
    return buffer.getvalue()


@pytest.fixture
def client(monkeypatch, tmp_path) -> WorldBankCommodities:
    """A client wired to synthetic workbooks with an isolated on-disk cache."""
    wb = WorldBankCommodities(cache_dir=tmp_path)

    monthly = _build_workbook_bytes("Monthly Prices", ["1960M01", "1960M02", "1960M03"])
    annual = _build_workbook_bytes("Annual Prices (Nominal)", ["1960", "1961", "1962"])

    def fake_download(self, freq: str) -> bytes:
        return annual if freq.startswith("annual") else monthly

    # Replace the network+cache layer with our in-memory workbooks.
    monkeypatch.setattr(WorldBankCommodities, "_download_workbook", fake_download)
    return wb


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #


def test_commodity_str():
    assert str(Commodity("Crude oil, Brent", "$/bbl")) == "Crude oil, Brent ($/bbl)"


def test_find_header_rows_detects_units_row():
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


def test_find_header_rows_raises_without_units():
    raw = pd.DataFrame([["only", "plain", "text"], ["no", "units", "here"]])
    with pytest.raises(RuntimeError, match="units header row"):
        WorldBankCommodities._find_header_rows(raw)


def test_parse_period_monthly():
    out = WorldBankCommodities._parse_period(
        pd.Series(["1960M01", "2020M12"]), "monthly"
    )
    assert list(out) == [pd.Timestamp("1960-01-01"), pd.Timestamp("2020-12-01")]


def test_parse_period_annual():
    out = WorldBankCommodities._parse_period(pd.Series(["1960", "2024"]), "annual")
    assert list(out) == [pd.Timestamp("1960-01-01"), pd.Timestamp("2024-01-01")]


def test_to_numeric_maps_na_tokens():
    out = wbc._to_numeric(pd.Series(["1.5", "…", "..", "n/a", "3"]))
    assert out.tolist()[0] == 1.5
    assert out.tolist()[4] == 3.0
    assert out.isna().sum() == 3  # "…", "..", "n/a"


# --------------------------------------------------------------------------- #
# URL discovery
# --------------------------------------------------------------------------- #


class _FakeResponse:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self) -> None:  # pragma: no cover - trivial
        pass


def test_discover_urls_parses_links(monkeypatch):
    html = """
      <a href="https://thedocs.worldbank.org/x/CMO-Historical-Data-Monthly.xlsx">m</a>
      <a href="https://thedocs.worldbank.org/x/CMO-Historical-Data-Annual.xlsx">a</a>
    """
    wb = WorldBankCommodities(cache_dir=None)
    monkeypatch.setattr(wb.session, "get", lambda *a, **k: _FakeResponse(html))

    urls = wb.discover_urls()
    assert urls["monthly"].endswith("Monthly.xlsx")
    assert urls["annual"].endswith("Annual.xlsx")


def test_discover_urls_raises_when_empty(monkeypatch):
    wb = WorldBankCommodities(cache_dir=None)
    monkeypatch.setattr(wb.session, "get", lambda *a, **k: _FakeResponse("<html/>"))
    with pytest.raises(RuntimeError, match="Could not find"):
        wb.discover_urls()


# --------------------------------------------------------------------------- #
# Parsing / public API
# --------------------------------------------------------------------------- #


def test_list_commodities(client):
    df = client.list_commodities("monthly")
    assert list(df.columns) == ["commodity", "unit"]
    assert df["commodity"].tolist() == ["Crude oil, Brent", "Natural gas, Europe"]
    # Units are stored without the surrounding parentheses.
    assert df.loc[df["commodity"] == "Crude oil, Brent", "unit"].item() == "$/bbl"


def test_get_prices_long_shape_and_na_dropped(client):
    df = client.get_prices("monthly")
    assert list(df.columns) == ["date", "commodity", "price", "unit"]
    # 3 Brent + 2 gas (first gas value was the NA token and is dropped).
    assert len(df) == 5
    assert df["price"].isna().sum() == 0


def test_get_prices_wide(client):
    wide = client.get_prices("monthly", wide=True)
    assert list(wide.columns) == ["Crude oil, Brent", "Natural gas, Europe"]
    assert wide.index.name == "date"
    assert wide.loc[pd.Timestamp("1960-01-01"), "Crude oil, Brent"] == 10.0
    # The NA cell surfaces as a NaN in wide form.
    assert pd.isna(wide.loc[pd.Timestamp("1960-01-01"), "Natural gas, Europe"])


def test_get_prices_commodity_filter_substring(client):
    df = client.get_prices("monthly", commodities=["crude oil"])
    assert set(df["commodity"]) == {"Crude oil, Brent"}


def test_get_prices_bad_filter_raises(client):
    with pytest.raises(ValueError, match="No commodities matched"):
        client.get_prices("monthly", commodities=["platinum"])


def test_get_prices_date_bounds(client):
    df = client.get_prices("monthly", start="1960-02", end="1960-02")
    assert df["date"].unique().tolist() == [pd.Timestamp("1960-02-01")]


def test_get_prices_unknown_freq_raises(client):
    with pytest.raises(ValueError, match="Unknown freq"):
        client.get_prices("weekly")


def test_annual_frequency(client):
    df = client.get_prices("annual")
    assert df["date"].min() == pd.Timestamp("1960-01-01")
    assert df["date"].max() == pd.Timestamp("1962-01-01")


def test_frame_is_memoised(client, monkeypatch):
    calls = {"n": 0}
    original = client._download_workbook

    def counting_download(freq):
        calls["n"] += 1
        return original(freq)

    monkeypatch.setattr(client, "_download_workbook", counting_download)
    client.get_prices("monthly")
    client.get_prices("monthly")  # second call should hit the in-memory cache
    assert calls["n"] == 1


def test_to_csv_long(client, tmp_path):
    path = client.to_csv(tmp_path / "out.csv", freq="monthly")
    assert path.exists()
    back = pd.read_csv(path)
    assert "commodity" in back.columns and len(back) == 5


# --------------------------------------------------------------------------- #
# Disk cache + CLI
# --------------------------------------------------------------------------- #


def test_disk_cache_avoids_second_http_hit(monkeypatch, tmp_path):
    wb = WorldBankCommodities(cache_dir=tmp_path)
    wb._url_cache = {"monthly": "http://example/monthly.xlsx"}
    monthly = _build_workbook_bytes("Monthly Prices", ["1960M01"])

    calls = {"n": 0}

    def fake_get(url, timeout=None):
        calls["n"] += 1

        class _R:
            content = monthly

            def raise_for_status(self):
                pass

        return _R()

    monkeypatch.setattr(wb.session, "get", fake_get)

    first = wb._download_workbook("monthly")
    second = wb._download_workbook("monthly")  # served from disk cache
    assert first == second
    assert calls["n"] == 1


# --------------------------------------------------------------------------- #
# Incremental update
# --------------------------------------------------------------------------- #


def test_select_new_picks_newer_and_unseen():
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


def test_select_new_empty_existing_returns_all():
    fresh = pd.DataFrame({"date": [pd.Timestamp("1960-01-01")], "commodity": ["X"]})
    out = WorldBankCommodities._select_new(fresh, fresh.iloc[0:0])
    assert len(out) == 1


def test_update_csv_first_run_writes_everything(client, tmp_path):
    path = tmp_path / "prices.csv"
    new = client.update_csv(path, freq="monthly")
    assert path.exists()
    assert len(new) == 5  # full extract on first run
    assert len(pd.read_csv(path)) == 5


def test_update_csv_appends_only_new(client, tmp_path):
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
    assert (
        pd.Timestamp("1960-01-01")
        not in new[new["commodity"] == "Crude oil, Brent"]["date"].tolist()
    )

    # File now holds the full, de-duplicated history.
    combined = pd.read_csv(path)
    assert len(combined) == 5


def test_update_csv_idempotent_second_run(client, tmp_path):
    path = tmp_path / "prices.csv"
    client.update_csv(path, freq="monthly")
    new = client.update_csv(path, freq="monthly")  # nothing left to add
    assert new.empty
    assert len(pd.read_csv(path)) == 5


def test_cli_update_requires_out(client, monkeypatch):
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda *a, **k: client)
    with pytest.raises(SystemExit):
        wbc.main(["--update", "--freq", "monthly"])


def test_cli_update(client, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda *a, **k: client)
    out = tmp_path / "prices.csv"
    rc = wbc.main(["--update", "--freq", "monthly", "--out", str(out)])
    assert rc == 0
    assert "Appended 5 new rows" in capsys.readouterr().out


def test_cli_list(client, monkeypatch, capsys):
    # Point the CLI's constructed client at our synthetic-workbook instance.
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda *a, **k: client)
    rc = wbc.main(["--list", "--freq", "monthly"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "Crude oil, Brent" in out


def test_cli_writes_csv(client, monkeypatch, tmp_path):
    monkeypatch.setattr(wbc, "WorldBankCommodities", lambda *a, **k: client)
    out = tmp_path / "cli.csv"
    rc = wbc.main(["--freq", "monthly", "--wide", "--out", str(out)])
    assert rc == 0
    assert out.exists()
    df = pd.read_csv(out)
    assert "Crude oil, Brent" in df.columns
