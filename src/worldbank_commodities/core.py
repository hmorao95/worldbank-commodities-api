"""Wrapper around the World Bank "Pink Sheet" (Commodity Markets) price data.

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

Example:
    >>> from worldbank_commodities import WorldBankCommodities
    >>> wb = WorldBankCommodities()
    >>> wb.list_commodities()                       # names + units
    >>> wb.get_prices(freq="monthly")               # tidy long DataFrame
    >>> wb.get_prices(                              # wide, filtered
    ...     freq="monthly",
    ...     commodities=["Crude oil, Brent", "Natural gas, Europe"],
    ...     start="2000-01",
    ...     wide=True,
    ... )
    >>> wb.to_csv("commodities_monthly.csv", freq="monthly")

Command line:
    worldbank-commodities --list
    worldbank-commodities --freq monthly --out prices.csv
    worldbank-commodities --freq monthly --commodity "Crude oil, Brent" \
        --start 2010-01 --wide --out brent.csv
"""

from __future__ import annotations

import io
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

import pandas as pd
import requests

if TYPE_CHECKING:
    from collections.abc import Iterable

__all__ = ["Commodity", "WorldBankCommodities"]

# Official Commodity Markets page; we scrape it for the current workbook links
# rather than hardcoding URLs, because the World Bank rotates the hash monthly.
_LANDING_PAGE = "https://www.worldbank.org/en/research/commodity-markets"

# Matches the absolute .xlsx links to the Pink Sheet workbooks on that page.
_XLSX_RE = re.compile(r"https://thedocs\.worldbank\.org[^\"'<> ]+\.xlsx")

# Some World Bank endpoints reject requests without a browser-like User-Agent.
_USER_AGENT = (
    "Mozilla/5.0 (compatible; worldbank-commodities-wrapper/1.0; "
    "+https://www.worldbank.org/en/research/commodity-markets)"
)

# Tokens the World Bank uses for "not available" that must become NaN. The
# ellipsis appears both as the proper unicode char and as a mojibake byte
# depending on how the workbook was encoded.
_NA_TOKENS = {"", "..", "...", "…", "�", "n/a", "na", "-"}


@dataclass(frozen=True)
class Commodity:
    """Metadata for a single commodity series.

    Attributes:
        name: Human-readable series name, e.g. ``"Crude oil, Brent"``.
        unit: Unit of quotation without parentheses, e.g. ``"$/bbl"``.
    """

    name: str
    unit: str

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        """Return a ``name (unit)`` representation."""
        return f"{self.name} ({self.unit})"


class WorldBankCommodities:
    """Client for World Bank Pink Sheet commodity price data.

    Args:
        cache_dir: Directory used to cache the downloaded Excel workbooks.
            Defaults to ``~/.cache/worldbank_commodities``. Pass ``None`` to
            disable on-disk caching entirely.
        cache_ttl_hours: How long a cached workbook is considered fresh. The
            Pink Sheet updates monthly, so 24 h is a sensible default.
        timeout: Per-request timeout in seconds.
        session: Optional pre-configured :class:`requests.Session` (e.g. one
            already set up to go through a corporate proxy).
    """

    # Sheet names differ between the monthly and annual workbooks, so map each
    # supported frequency to the exact worksheet that holds its price table.
    _SHEETS: ClassVar[dict[str, str]] = {
        "monthly": "Monthly Prices",
        "annual": "Annual Prices (Nominal)",
        "annual_real": "Annual Prices (Real)",
    }

    def __init__(
        self,
        cache_dir: str | Path | None = None,
        cache_ttl_hours: float = 24.0,
        timeout: float = 60.0,
        session: requests.Session | None = None,
    ) -> None:
        """Initialise the client (see class docstring for argument details)."""
        # Default the cache to a per-user directory; an explicit ``None`` keeps
        # caching off (handy for tests and one-off scripts).
        if cache_dir is None:
            cache_dir = Path.home() / ".cache" / "worldbank_commodities"
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

        self.cache_ttl_seconds = cache_ttl_hours * 3600.0
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.setdefault("User-Agent", _USER_AGENT)

        # In-memory memoisation so repeated calls in one process are free.
        self._url_cache: dict[str, str] = {}
        self._frame_cache: dict[str, pd.DataFrame] = {}
        self._meta_cache: dict[str, list[Commodity]] = {}

    # ------------------------------------------------------------------ #
    # URL discovery
    # ------------------------------------------------------------------ #
    def discover_urls(self, force: bool = False) -> dict[str, str]:
        """Scrape the landing page for the current Monthly/Annual xlsx URLs.

        Args:
            force: Re-scrape even if URLs were already discovered this session.

        Returns:
            Mapping like ``{"monthly": <url>, "annual": <url>}``. Either key may
            be absent if the page only exposes one of the workbooks.

        Raises:
            RuntimeError: If no Pink Sheet ``.xlsx`` links are found, which
                usually means the page layout changed.
        """
        # Serve the memoised result unless the caller explicitly forces a fetch.
        if self._url_cache and not force:
            return self._url_cache

        resp = self.session.get(_LANDING_PAGE, timeout=self.timeout)
        resp.raise_for_status()
        # Sort for determinism: if the page ever lists more than one candidate
        # per frequency, we must always pick the same one across runs. Prefer
        # links mentioning "historical" (the full back-series workbook).
        found = sorted(
            set(_XLSX_RE.findall(resp.text)),
            key=lambda u: (0 if "historical" in u.lower() else 1, u),
        )

        # Bucket each discovered link by frequency using its filename; the first
        # match wins thanks to the deterministic ordering above.
        urls: dict[str, str] = {}
        for url in found:
            low = url.lower()
            if "monthly" in low:
                urls.setdefault("monthly", url)
            elif "annual" in low:
                urls.setdefault("annual", url)
        if not urls:
            msg = (
                "Could not find any Pink Sheet .xlsx links on "
                f"{_LANDING_PAGE}. The page layout may have changed."
            )
            raise RuntimeError(msg)
        self._url_cache = urls
        return urls

    def _resolve_url(self, freq: str) -> str:
        """Return the workbook URL backing a given frequency.

        Args:
            freq: One of the keys in :attr:`_SHEETS`.

        Returns:
            The download URL for the monthly or annual workbook.

        Raises:
            RuntimeError: If the required workbook URL was not discovered.
        """
        urls = self.discover_urls()
        # Both annual variants (nominal/real) live in the same annual workbook.
        key = "annual" if freq.startswith("annual") else "monthly"
        if key not in urls:
            msg = f"No {key!r} workbook URL discovered ({urls})."
            raise RuntimeError(msg)
        return urls[key]

    # ------------------------------------------------------------------ #
    # Download + cache
    # ------------------------------------------------------------------ #
    def _download_workbook(self, freq: str) -> bytes:
        """Fetch the raw ``.xlsx`` bytes for a frequency, using the disk cache.

        Args:
            freq: One of the keys in :attr:`_SHEETS`.

        Returns:
            The workbook file contents as bytes.
        """
        key = "annual" if freq.startswith("annual") else "monthly"
        cache_file = self.cache_dir / f"CMO-{key}.xlsx" if self.cache_dir else None

        # Return the cached copy while it is still within its TTL.
        if cache_file and cache_file.exists():
            age = time.time() - cache_file.stat().st_mtime
            if age < self.cache_ttl_seconds:
                return cache_file.read_bytes()

        # Cache miss (or stale): download fresh and persist for next time.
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
        """Locate the header rows in a raw Pink Sheet worksheet.

        The workbooks have a few title/description rows of varying height, so
        header positions are not fixed. We anchor on the *units* row, whose
        cells look like ``($/bbl)`` or ``($/mt)``; commodity names sit directly
        above it and the data begins directly below.

        Args:
            raw: The worksheet read with ``header=None`` (positional indexing).

        Returns:
            A ``(names_row, units_row, first_data_row)`` triple of 0-based row
            indices.

        Raises:
            RuntimeError: If no plausible units row can be located.
        """
        # A cell is a "unit" if it is entirely wrapped in parentheses.
        unit_re = re.compile(r"^\s*\(.*\)\s*$")
        best_row, best_score = None, 0
        # Only the first handful of rows can be headers; scan those and pick the
        # row with the most parenthesised cells as the units row.
        for i in range(min(15, len(raw))):
            cells = [str(c) for c in raw.iloc[i, 1:] if pd.notna(c)]
            if not cells:
                continue
            score = sum(bool(unit_re.match(c)) for c in cells)
            if score > best_score:
                best_score, best_row = score, i
        if best_row is None:
            msg = "Could not locate the units header row."
            raise RuntimeError(msg)
        return best_row - 1, best_row, best_row + 1

    @staticmethod
    def _parse_period(series: pd.Series, freq: str) -> pd.Series:
        """Convert the first-column period labels into Timestamps.

        Args:
            series: The raw first column of the data block.
            freq: ``"monthly"`` parses ``"1960M01"``-style labels; anything else
                is treated as annual and parses a bare four-digit year.

        Returns:
            A Series of period-start Timestamps; unparseable labels become
            ``NaT``.
        """
        s = series.astype(str).str.strip()
        if freq == "monthly":
            # Monthly labels look like "1960M01" -> "1960-01".
            dt = pd.to_datetime(
                s.str.replace(r"M", "-", regex=True), format="%Y-%m", errors="coerce"
            )
        else:
            # Annual labels are a bare year such as "1960"; grab the digits.
            dt = pd.to_datetime(
                s.str.extract(r"(\d{4})")[0], format="%Y", errors="coerce"
            )
        return dt

    def _load(self, freq: str) -> tuple[pd.DataFrame, list[Commodity]]:
        """Download, parse and memoise the price table for a frequency.

        Args:
            freq: One of the keys in :attr:`_SHEETS`.

        Returns:
            A ``(long_dataframe, commodity_metadata)`` tuple. The long frame has
            columns ``[date, commodity, price, unit]``.

        Raises:
            ValueError: If ``freq`` is not a supported frequency.
        """
        # Fast path: already parsed this frequency in the current process.
        if freq in self._frame_cache:
            return self._frame_cache[freq], self._meta_cache[freq]

        sheet = self._SHEETS.get(freq)
        if sheet is None:
            msg = f"Unknown freq {freq!r}. Choose from {sorted(self._SHEETS)}."
            raise ValueError(msg)

        # Read the whole sheet positionally; the header layout is handled below.
        content = self._download_workbook(freq)
        raw = pd.read_excel(io.BytesIO(content), sheet_name=sheet, header=None)

        names_row, units_row, data_row = self._find_header_rows(raw)
        commodities, value_cols = self._column_metadata(
            raw.iloc[names_row], raw.iloc[units_row]
        )

        # Slice the data block and turn the first column into real dates.
        data = raw.iloc[data_row:]
        period = self._parse_period(data.iloc[:, 0], freq)
        long = self._assemble_long(data, period, commodities, value_cols)

        # Memoise both the frame and the metadata for subsequent calls.
        self._frame_cache[freq] = long
        self._meta_cache[freq] = commodities
        return long, commodities

    @staticmethod
    def _column_metadata(
        names: pd.Series, units: pd.Series
    ) -> tuple[list[Commodity], list[int]]:
        """Extract commodity metadata and the positions of the value columns.

        Args:
            names: The commodity-name header row (column 0 is the period label).
            units: The units header row aligned with ``names``.

        Returns:
            A ``(commodities, value_cols)`` tuple, where ``value_cols`` are the
            integer column positions that carry a named commodity.
        """
        commodities: list[Commodity] = []
        value_cols: list[int] = []
        # Column 0 holds the period label, so start scanning from column 1.
        for col in range(1, len(names)):
            name = names.iloc[col]
            if pd.isna(name):
                continue
            unit = units.iloc[col]
            unit_str = "" if pd.isna(unit) else str(unit).strip().strip("()")
            commodities.append(Commodity(name=str(name).strip(), unit=unit_str))
            value_cols.append(col)
        return commodities, value_cols

    @staticmethod
    def _assemble_long(
        data: pd.DataFrame,
        period: pd.Series,
        commodities: list[Commodity],
        value_cols: list[int],
    ) -> pd.DataFrame:
        """Build the tidy long DataFrame from the parsed data block.

        Args:
            data: The raw rows below the header (positional columns).
            period: Parsed period-start dates aligned with ``data``'s rows.
            commodities: Metadata for each captured commodity column.
            value_cols: Positions of the value columns within ``data``.

        Returns:
            A long DataFrame with columns ``[date, commodity, price, unit]``.
        """
        # Keep only the value columns and coerce their contents to numeric.
        values = data.iloc[:, value_cols].copy()
        values.columns = [c.name for c in commodities]
        values = values.apply(_to_numeric)

        # Wide, date-indexed view; drop rows whose period failed to parse.
        wide = values.set_axis(period, axis=0)
        wide.index.name = "date"
        wide = wide[wide.index.notna()]

        # Melt to tidy long form and attach the unit for each commodity.
        long = (
            wide.reset_index()
            .melt(id_vars="date", var_name="commodity", value_name="price")
            .dropna(subset=["price"])
            .sort_values(["commodity", "date"])
            .reset_index(drop=True)
        )
        units_map = {c.name: c.unit for c in commodities}
        long["unit"] = long["commodity"].map(units_map)
        return long

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def list_commodities(self, freq: str = "monthly") -> pd.DataFrame:
        """List the available commodities and their units.

        Args:
            freq: Which workbook to describe (``"monthly"``, ``"annual"`` or
                ``"annual_real"``).

        Returns:
            A DataFrame with ``commodity`` and ``unit`` columns.
        """
        _, meta = self._load(freq)
        return pd.DataFrame([{"commodity": c.name, "unit": c.unit} for c in meta])

    def get_prices(
        self,
        freq: str = "monthly",
        commodities: Iterable[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
    ) -> pd.DataFrame:
        """Fetch commodity prices, optionally filtered by name and date.

        Args:
            freq: ``"monthly"``, ``"annual"`` (nominal) or ``"annual_real"``.
            commodities: Iterable of commodity names (see
                :meth:`list_commodities`). Matching is case-insensitive and
                substring-based, so ``"crude oil"`` returns all crude-oil
                series. ``None`` returns every commodity.
            start: Inclusive lower date bound, anything ``pandas`` understands
                (e.g. ``"2000"``, ``"2000-01"``, ``"2000-01-01"``).
            end: Inclusive upper date bound, same accepted formats as ``start``.
            wide: If ``True`` return a wide table (one column per commodity,
                indexed by date). Otherwise return a tidy long table with
                columns ``[date, commodity, price, unit]``.

        Returns:
            The requested prices as a long or wide DataFrame.

        Raises:
            ValueError: If ``commodities`` is given but matches nothing.
        """
        long, _ = self._load(freq)
        out = long

        # Optional case-insensitive substring filter on the commodity name.
        if commodities is not None:
            wanted = [c.lower() for c in commodities]
            mask = (
                out["commodity"]
                .str.lower()
                .apply(lambda name: any(w in name for w in wanted))
            )
            out = out[mask]
            if out.empty:
                msg = (
                    f"No commodities matched {list(commodities)!r}. "
                    "Use list_commodities() to see valid names."
                )
                raise ValueError(msg)

        # Inclusive date bounds; either side may be omitted.
        if start is not None:
            out = out[out["date"] >= pd.to_datetime(start)]
        if end is not None:
            out = out[out["date"] <= pd.to_datetime(end)]

        out = out.reset_index(drop=True)
        if not wide:
            return out

        # Pivot to one column per commodity, chronologically ordered. Use
        # ``pivot`` (not ``pivot_table``) so a duplicate (date, commodity) pair
        # raises loudly instead of being silently averaged away.
        pivoted = out.pivot(  # ruff: ignore[pandas-use-of-dot-pivot-or-unstack]
            index="date", columns="commodity", values="price"
        )
        return pivoted.sort_index()

    # Columns that uniquely identify a single observation.
    _KEY_COLUMNS: ClassVar[list[str]] = ["commodity", "date"]

    @staticmethod
    def _coerce_long(existing: pd.DataFrame | str | Path) -> pd.DataFrame:
        """Normalise an "already extracted" source into a long DataFrame.

        Args:
            existing: Either an in-memory long DataFrame or a path to a
                long-format CSV previously produced by this wrapper.

        Returns:
            A copy with a datetime ``date`` column and the required key/price
            columns present.

        Raises:
            ValueError: If the source lacks the expected long-format columns.
        """
        required = {*WorldBankCommodities._KEY_COLUMNS, "price"}
        if isinstance(existing, (str, Path)):
            frame = pd.read_csv(existing)
            source = str(existing)
        else:
            frame = existing.copy()
            source = "the provided DataFrame"

        if not required.issubset(frame.columns):
            msg = (
                f"{source} is not a long-format extract (expected columns "
                f"{sorted(required)})."
            )
            raise ValueError(msg)

        frame["date"] = pd.to_datetime(frame["date"])
        return frame

    @classmethod
    def _select_new(
        cls,
        fresh: pd.DataFrame,
        existing: pd.DataFrame,
        *,
        include_revisions: bool = True,
    ) -> pd.DataFrame:
        """Return the rows of ``fresh`` that are new (or revised) vs ``existing``.

        A fresh row is selected when its ``(commodity, date)`` key is absent
        from ``existing`` — a brand-new observation, or a commodity that was
        never extracted before. When ``include_revisions`` is true, rows whose
        key exists but whose ``price`` differs (a World Bank back-revision) are
        also selected.

        Args:
            fresh: A freshly fetched long DataFrame (``[date, commodity, ...]``).
            existing: The previously saved long DataFrame.
            include_revisions: Also select rows whose stored price changed.

        Returns:
            The subset of ``fresh`` to add/upsert, in ``fresh``'s column order.
        """
        if existing.empty:
            return fresh

        # Left-join each fresh row to its stored price (if any) on the key.
        prior = existing[[*cls._KEY_COLUMNS, "price"]].rename(
            columns={"price": "_prev_price"}
        )
        merged = fresh.merge(prior, on=cls._KEY_COLUMNS, how="left")
        # New if the key was never stored.
        selected = merged["_prev_price"].isna()
        if include_revisions:
            # Revised if the stored price differs from the fresh one.
            selected |= merged["_prev_price"].notna() & (
                merged["price"] != merged["_prev_price"]
            )
        return fresh[selected.to_numpy()].reset_index(drop=True)

    def new_observations(
        self,
        existing: pd.DataFrame | str | Path,
        freq: str = "monthly",
        commodities: Iterable[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        *,
        include_revisions: bool = True,
    ) -> pd.DataFrame:
        """Fetch only the observations missing from an already-extracted set.

        Given what you have already pulled (a long DataFrame or a long CSV
        path), this fetches the latest data and returns **only** the rows you do
        not yet have: newer dates for commodities you already track and every
        row of commodities you have never extracted. With ``include_revisions``
        (the default) it also returns rows the World Bank has since revised.

        This is the file-free building block behind :meth:`update_csv`; use it
        when you want the delta in memory to append to your own store.

        Args:
            existing: Prior extract — a long DataFrame or a path to a long CSV.
            freq: ``"monthly"``, ``"annual"`` or ``"annual_real"``.
            commodities: Optional commodity filter (see :meth:`get_prices`).
            start: Optional inclusive lower date bound.
            end: Optional inclusive upper date bound.
            include_revisions: Also include values the World Bank has revised.

        Returns:
            A long DataFrame of just the missing (and optionally revised) rows,
            empty if ``existing`` is already up to date.
        """
        existing_long = self._coerce_long(existing)
        fresh = self.get_prices(
            freq=freq, commodities=commodities, start=start, end=end, wide=False
        )
        return self._select_new(
            fresh, existing_long, include_revisions=include_revisions
        )

    def update_csv(
        self,
        path: str | Path,
        freq: str = "monthly",
        commodities: Iterable[str] | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> pd.DataFrame:
        """Incrementally update a long-format CSV with new or revised rows.

        On the first run (file missing) this behaves like a full extract. On
        later runs it reads what was already saved, fetches the latest data, and
        upserts on ``(commodity, date)`` — appending new observations **and**
        overwriting any values the World Bank has since revised — so re-running
        it monthly keeps recently published months correct rather than frozen at
        their first (preliminary) value.

        Note:
            This works on the tidy *long* format (``[date, commodity, price,
            unit]``); it is not intended for wide CSVs, whose incremental
            merging is ambiguous.

        Args:
            path: Long-format CSV to create or update in place.
            freq: ``"monthly"``, ``"annual"`` or ``"annual_real"``.
            commodities: Optional commodity filter (see :meth:`get_prices`).
            start: Optional inclusive lower date bound.
            end: Optional inclusive upper date bound.

        Returns:
            A DataFrame of the rows that were newly added or revised (empty if
            the file was already up to date).

        Raises:
            ValueError: If the existing file is not in the expected long format.
        """
        path = Path(path)
        fresh = self.get_prices(
            freq=freq, commodities=commodities, start=start, end=end, wide=False
        )

        # First run: nothing on disk yet, so write the whole extract.
        if not path.exists():
            fresh.to_csv(path, index=False)
            return fresh

        # Load prior history and guard against a wrong-shaped (e.g. wide) file.
        existing = self._coerce_long(path)
        changed = self._select_new(fresh, existing)
        if changed.empty:
            return changed  # already up to date; leave the file untouched

        # Upsert: concat then keep the fresh row wherever a key collides, so
        # revised values overwrite stale ones while unseen history is retained.
        combined = (
            pd.concat([existing, fresh], ignore_index=True)
            .drop_duplicates(subset=self._KEY_COLUMNS, keep="last")
            .sort_values(self._KEY_COLUMNS)
            .reset_index(drop=True)
        )
        combined.to_csv(path, index=False)
        return changed

    def to_csv(self, path: str | Path, **kwargs: Any) -> Path:
        """Fetch prices and write them to a CSV file.

        Args:
            path: Destination CSV path.
            **kwargs: Forwarded verbatim to :meth:`get_prices` (``freq``,
                ``commodities``, ``start``, ``end``, ``wide``).

        Returns:
            The path that was written (as a :class:`~pathlib.Path`).
        """
        frame = self.get_prices(**kwargs)
        path = Path(path)
        # Only wide frames carry a meaningful (date) index worth writing out.
        frame.to_csv(path, index=bool(kwargs.get("wide")))
        return path


def _to_numeric(col: pd.Series) -> pd.Series:
    """Coerce a column to float, mapping World Bank NA tokens to NaN.

    Args:
        col: A raw column that may contain the sentinel strings in
            :data:`_NA_TOKENS` alongside real numbers.

    Returns:
        The column as floats, with sentinels and unparseable values as NaN.
    """
    # Replace known "not available" sentinels with None before numeric coercion
    # so pandas does not choke on them or silently keep them as objects.
    cleaned = col.map(
        lambda v: (
            None if (isinstance(v, str) and v.strip().lower() in _NA_TOKENS) else v
        )
    )
    return pd.to_numeric(cleaned, errors="coerce")


# ---------------------------------------------------------------------- #
# CLI
# ---------------------------------------------------------------------- #
class _Cli:
    """Command-line facade over :class:`WorldBankCommodities`.

    `python-fire <https://github.com/google/python-fire>`_ turns each method
    here into a subcommand and each parameter into a flag, so the CLI mirrors
    the library without any hand-written argument parsing. Methods return
    display-ready text (or a status line) so Fire prints results cleanly rather
    than introspecting the returned DataFrame.
    """

    def __init__(self) -> None:
        """Initialise the CLI with a default client."""
        self._wb = WorldBankCommodities()

    def list_commodities(self, freq: str = "monthly") -> str:
        """List the available commodities and their units."""
        return self._wb.list_commodities(freq).to_string(index=False)

    def get_prices(
        self,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
        out: str | None = None,
    ) -> str:
        """Fetch prices; print them, or write them to ``out`` if given."""
        frame = self._wb.get_prices(
            freq=freq, commodities=commodities, start=start, end=end, wide=wide
        )
        if out is not None:
            frame.to_csv(out, index=wide)
            return f"Wrote {len(frame):,} rows -> {out}"
        return frame.to_string(index=wide)

    def to_csv(
        self,
        path: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        wide: bool = False,
    ) -> str:
        """Write prices to a CSV file and report the row count."""
        self._wb.to_csv(
            path,
            freq=freq,
            commodities=commodities,
            start=start,
            end=end,
            wide=wide,
        )
        return f"Wrote {path}"

    def update_csv(
        self,
        path: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> str:
        """Incrementally update a long-format CSV; report rows added or revised."""
        changed = self._wb.update_csv(
            path, freq=freq, commodities=commodities, start=start, end=end
        )
        return f"Wrote {len(changed):,} new/revised rows -> {path}"

    def new_observations(
        self,
        existing: str,
        freq: str = "monthly",
        commodities: list[str] | None = None,
        start: str | None = None,
        end: str | None = None,
        include_revisions: bool = True,
    ) -> str:
        """Print the rows missing from an existing long-format CSV."""
        missing = self._wb.new_observations(
            existing,
            freq=freq,
            commodities=commodities,
            start=start,
            end=end,
            include_revisions=include_revisions,
        )
        return missing.to_string(index=False)


def main() -> None:
    """Run the Fire-generated command-line interface.

    Every method of :class:`_Cli` becomes a subcommand and its parameters
    become flags, generated automatically by Fire. For example::

        worldbank-commodities list_commodities --freq monthly
        worldbank-commodities get_prices --freq monthly --wide
        worldbank-commodities to_csv prices.csv --freq monthly
        worldbank-commodities update_csv prices.csv --freq monthly
        worldbank-commodities new_observations prices.csv --freq monthly
    """
    import fire

    fire.Fire(_Cli, name="worldbank-commodities")


if __name__ == "__main__":
    main()
