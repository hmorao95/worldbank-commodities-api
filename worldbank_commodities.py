"""
worldbank_commodities.py
========================

A small, dependency-light wrapper around the **World Bank "Pink Sheet"**
(Commodity Markets) price data.

The World Bank publishes monthly and annual commodity price series (crude oil,
natural gas, coal, metals, agricultural products, fertilizers, precious metals,
etc.) as Excel workbooks whose download URLs carry a monthly-changing hash.
This module:

  * auto-discovers the *current* download URLs from the official page,
  * downloads and parses the quirky multi-row-header sheets into tidy
    ``pandas`` DataFrames (long or wide),
  * caches the raw workbook on disk to avoid re-downloading,
  * exposes commodity metadata (name + unit) and simple filtering helpers.

Data source (public, no API key):
    https://www.worldbank.org/en/research/commodity-markets

Quick start
-----------
    from worldbank_commodities import WorldBankCommodities

    wb = WorldBankCommodities()

    # List available commodities
    print(wb.list_commodities())

    # Tidy long DataFrame of monthly prices
    df = wb.get_prices(freq="monthly")

    # Just crude oil + natural gas since 2000, wide format
    oil = wb.get_prices(
        freq="monthly",
        commodities=["Crude oil, Brent", "Natural gas, Europe"],
        start="2000-01",
        wide=True,
    )

    # Save to CSV
    wb.to_csv("commodities_monthly.csv", freq="monthly")

CLI
---
    python worldbank_commodities.py --list
    python worldbank_commodities.py --freq monthly --out prices.csv
    python worldbank_commodities.py --freq monthly --commodity "Crude oil, Brent" \
        --start 2010-01 --wide --out brent.csv
"""

from __future__ import annotations

import argparse
import io
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

import pandas as pd
import requests

__all__ = ["WorldBankCommodities", "Commodity"]

_LANDING_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
_XLSX_RE = re.compile(r"https://thedocs\.worldbank\.org[^\"'<> ]+\.xlsx")
_USER_AGENT = (
    "Mozilla/5.0 (compatible; worldbank-commodities-wrapper/1.0; "
    "+https://www.worldbank.org/en/research/commodity-markets)"
)
# Characters the World Bank uses for "not available" that must become NaN.
_NA_TOKENS = {"", "..", "...", "…", "�", "n/a", "na", "-"}


@dataclass(frozen=True)
class Commodity:
    """Metadata for a single commodity series."""

    name: str
    unit: str

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return f"{self.name} ({self.unit})"


class WorldBankCommodities:
    """Client for World Bank Pink Sheet commodity price data.

    Parameters
    ----------
    cache_dir:
        Directory used to cache the downloaded Excel workbooks. Defaults to
        ``~/.cache/worldbank_commodities``. Pass ``None`` to disable caching.
    cache_ttl_hours:
        How long a cached workbook is considered fresh. The Pink Sheet updates
        monthly, so 24 h is a sensible default.
    timeout:
        Per-request timeout in seconds.
    session:
        Optional pre-configured ``requests.Session`` (e.g. behind a proxy).
    """

    # Sheet names differ between the monthly and annual workbooks.
    _SHEETS = {
        "monthly": "Monthly Prices",
        "annual": "Annual Prices (Nominal)",
        "annual_real": "Annual Prices (Real)",
    }

    def __init__(
        self,
        cache_dir: Optional[str | Path] = None,
        cache_ttl_hours: float = 24.0,
        timeout: float = 60.0,
        session: Optional[requests.Session] = None,
    ) -> None:
        if cache_dir is None:
            cache_dir = Path.home() / ".cache" / "worldbank_commodities"
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.cache_ttl_seconds = cache_ttl_hours * 3600.0
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", _USER_AGENT)

        self._url_cache: dict[str, str] = {}
        self._frame_cache: dict[str, pd.DataFrame] = {}
        self._meta_cache: dict[str, list[Commodity]] = {}

    # ------------------------------------------------------------------ #
    # URL discovery
    # ------------------------------------------------------------------ #
    def discover_urls(self, force: bool = False) -> dict[str, str]:
        """Scrape the landing page for the current Monthly/Annual xlsx URLs.

        Returns a dict like ``{"monthly": <url>, "annual": <url>}``.
        """
        if self._url_cache and not force:
            return self._url_cache

        resp = self.session.get(_LANDING_PAGE, timeout=self.timeout)
        resp.raise_for_status()
        found = set(_XLSX_RE.findall(resp.text))

        urls: dict[str, str] = {}
        for url in found:
            low = url.lower()
            if "monthly" in low:
                urls["monthly"] = url
            elif "annual" in low:
                urls["annual"] = url
        if not urls:
            raise RuntimeError(
                "Could not find any Pink Sheet .xlsx links on "
                f"{_LANDING_PAGE}. The page layout may have changed."
            )
        self._url_cache = urls
        return urls

    def _resolve_url(self, freq: str) -> str:
        urls = self.discover_urls()
        key = "annual" if freq.startswith("annual") else "monthly"
        if key not in urls:
            raise RuntimeError(f"No {key!r} workbook URL discovered ({urls}).")
        return urls[key]

    # ------------------------------------------------------------------ #
    # Download + cache
    # ------------------------------------------------------------------ #
    def _download_workbook(self, freq: str) -> bytes:
        key = "annual" if freq.startswith("annual") else "monthly"
        cache_file = (
            self.cache_dir / f"CMO-{key}.xlsx" if self.cache_dir else None
        )
        if cache_file and cache_file.exists():
            age = time.time() - cache_file.stat().st_mtime
            if age < self.cache_ttl_seconds:
                return cache_file.read_bytes()

        url = self._resolve_url(freq)
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        content = resp.content
        if cache_file:
            cache_file.write_bytes(content)
        return content

    # ------------------------------------------------------------------ #
    # Parsing
    # ------------------------------------------------------------------ #
    @staticmethod
    def _find_header_rows(raw: pd.DataFrame) -> tuple[int, int, int]:
        """Locate (names_row, units_row, first_data_row) in a Pink Sheet.

        The units row is the row whose non-empty cells are mostly of the form
        ``($/bbl)``, ``($/mt)`` etc. Commodity names sit one row above it, and
        data begins on the first row below it.
        """
        unit_re = re.compile(r"^\s*\(.*\)\s*$")
        best_row, best_score = None, 0
        for i in range(min(15, len(raw))):
            cells = [str(c) for c in raw.iloc[i, 1:] if pd.notna(c)]
            if not cells:
                continue
            score = sum(bool(unit_re.match(c)) for c in cells)
            if score > best_score:
                best_score, best_row = score, i
        if best_row is None:
            raise RuntimeError("Could not locate the units header row.")
        return best_row - 1, best_row, best_row + 1

    @staticmethod
    def _parse_period(series: pd.Series, freq: str) -> pd.Series:
        """Convert the first column labels into Timestamps (period start)."""
        s = series.astype(str).str.strip()
        if freq == "monthly":
            # e.g. "1960M01"
            dt = pd.to_datetime(
                s.str.replace(r"M", "-", regex=True), format="%Y-%m", errors="coerce"
            )
        else:
            # Annual: a bare year like "1960"
            dt = pd.to_datetime(s.str.extract(r"(\d{4})")[0], format="%Y", errors="coerce")
        return dt

    def _load(self, freq: str) -> tuple[pd.DataFrame, list[Commodity]]:
        """Return (long_dataframe, commodity_metadata) for a frequency."""
        if freq in self._frame_cache:
            return self._frame_cache[freq], self._meta_cache[freq]

        sheet = self._SHEETS.get(freq)
        if sheet is None:
            raise ValueError(
                f"Unknown freq {freq!r}. Choose from {sorted(self._SHEETS)}."
            )

        content = self._download_workbook(freq)
        raw = pd.read_excel(io.BytesIO(content), sheet_name=sheet, header=None)

        names_row, units_row, data_row = self._find_header_rows(raw)
        names = raw.iloc[names_row]
        units = raw.iloc[units_row]

        # Build commodity metadata for every data column (col 0 = period).
        commodities: list[Commodity] = []
        col_names: list[str] = []
        for col in range(1, raw.shape[1]):
            name = names.iloc[col]
            if pd.isna(name):
                continue
            name = str(name).strip()
            unit = units.iloc[col]
            unit = "" if pd.isna(unit) else str(unit).strip().strip("()")
            commodities.append(Commodity(name=name, unit=unit))
            col_names.append(name)

        data = raw.iloc[data_row:].copy()
        period = self._parse_period(data.iloc[:, 0], freq)

        # Keep only the value columns we captured, coerce to numeric.
        value_cols = [c for c in range(1, raw.shape[1]) if pd.notna(names.iloc[c])]
        values = data.iloc[:, value_cols].copy()
        values.columns = col_names
        values = values.apply(_to_numeric)

        wide = values.set_axis(period, axis=0)
        wide.index.name = "date"
        wide = wide[wide.index.notna()]

        long = (
            wide.reset_index()
            .melt(id_vars="date", var_name="commodity", value_name="price")
            .dropna(subset=["price"])
            .sort_values(["commodity", "date"])
            .reset_index(drop=True)
        )
        units_map = {c.name: c.unit for c in commodities}
        long["unit"] = long["commodity"].map(units_map)

        self._frame_cache[freq] = long
        self._meta_cache[freq] = commodities
        return long, commodities

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def list_commodities(self, freq: str = "monthly") -> pd.DataFrame:
        """Return a DataFrame of available commodities and their units."""
        _, meta = self._load(freq)
        return pd.DataFrame(
            [{"commodity": c.name, "unit": c.unit} for c in meta]
        )

    def get_prices(
        self,
        freq: str = "monthly",
        commodities: Optional[Iterable[str]] = None,
        start: Optional[str] = None,
        end: Optional[str] = None,
        wide: bool = False,
    ) -> pd.DataFrame:
        """Fetch commodity prices.

        Parameters
        ----------
        freq:
            ``"monthly"``, ``"annual"`` (nominal), or ``"annual_real"``.
        commodities:
            Iterable of commodity names (see :meth:`list_commodities`). Matching
            is case-insensitive and substring-based, so ``"crude oil"`` returns
            all crude-oil series. ``None`` returns every commodity.
        start, end:
            Inclusive date bounds. Accept anything ``pandas`` understands,
            e.g. ``"2000"``, ``"2000-01"``, ``"2000-01-01"``.
        wide:
            If ``True`` return a wide table (one column per commodity, indexed
            by date). Otherwise return a tidy long table with columns
            ``[date, commodity, price, unit]``.
        """
        long, _ = self._load(freq)
        out = long

        if commodities is not None:
            wanted = [c.lower() for c in commodities]
            mask = out["commodity"].str.lower().apply(
                lambda name: any(w in name for w in wanted)
            )
            out = out[mask]
            if out.empty:
                raise ValueError(
                    f"No commodities matched {list(commodities)!r}. "
                    "Use list_commodities() to see valid names."
                )

        if start is not None:
            out = out[out["date"] >= pd.to_datetime(start)]
        if end is not None:
            out = out[out["date"] <= pd.to_datetime(end)]

        out = out.reset_index(drop=True)
        if not wide:
            return out

        return (
            out.pivot_table(index="date", columns="commodity", values="price")
            .sort_index()
        )

    def to_csv(self, path: str | Path, **kwargs) -> Path:
        """Convenience: fetch with :meth:`get_prices` and write a CSV."""
        df = self.get_prices(**kwargs)
        path = Path(path)
        df.to_csv(path, index=bool(kwargs.get("wide")))
        return path


def _to_numeric(col: pd.Series) -> pd.Series:
    """Coerce a column to float, mapping World Bank NA tokens to NaN."""
    cleaned = col.map(
        lambda v: (
            None
            if (isinstance(v, str) and v.strip().lower() in _NA_TOKENS)
            else v
        )
    )
    return pd.to_numeric(cleaned, errors="coerce")


# ---------------------------------------------------------------------- #
# CLI
# ---------------------------------------------------------------------- #
def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Extract World Bank Pink Sheet commodity price data.",
    )
    p.add_argument(
        "--freq",
        default="monthly",
        choices=["monthly", "annual", "annual_real"],
        help="Data frequency (default: monthly).",
    )
    p.add_argument(
        "--list",
        action="store_true",
        help="List available commodities and exit.",
    )
    p.add_argument(
        "--commodity",
        action="append",
        dest="commodities",
        metavar="NAME",
        help="Commodity filter (repeatable, substring match).",
    )
    p.add_argument("--start", help="Start date, e.g. 2000-01.")
    p.add_argument("--end", help="End date, e.g. 2024-12.")
    p.add_argument(
        "--wide", action="store_true", help="Wide format (one column per commodity)."
    )
    p.add_argument("--out", help="Write result to this CSV path.")
    p.add_argument(
        "--no-cache", action="store_true", help="Disable on-disk workbook cache."
    )
    return p


def main(argv: Optional[list[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    wb = WorldBankCommodities(cache_dir=None) if args.no_cache else WorldBankCommodities()

    if args.list:
        df = wb.list_commodities(freq=args.freq)
        with pd.option_context("display.max_rows", None, "display.width", 120):
            print(df.to_string(index=False))
        return 0

    df = wb.get_prices(
        freq=args.freq,
        commodities=args.commodities,
        start=args.start,
        end=args.end,
        wide=args.wide,
    )

    if args.out:
        path = Path(args.out)
        df.to_csv(path, index=args.wide)
        print(f"Wrote {len(df):,} rows -> {path}")
    else:
        with pd.option_context("display.max_rows", 40, "display.width", 140):
            print(df)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
