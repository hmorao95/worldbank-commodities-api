# worldbank-commodities

[![CI](https://github.com/hmorao95/worldbank-commodities/actions/workflows/ci.yml/badge.svg)](https://github.com/hmorao95/worldbank-commodities/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Checked with mypy](https://img.shields.io/badge/mypy-checked-2a6db2.svg)](https://mypy-lang.org/)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit)](https://github.com/pre-commit/pre-commit)
[![codecov](https://codecov.io/gh/hmorao95/worldbank-commodities/graph/badge.svg)](https://codecov.io/gh/hmorao95/worldbank-commodities)
[![Keep a Changelog](https://img.shields.io/badge/changelog-Keep%20a%20Changelog-orange.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

A small, dependency-light Python wrapper around the World Bank "Pink Sheet"
(Commodity Markets) price data.

The World Bank publishes monthly and annual commodity price series (crude oil,
natural gas, coal, metals, fertilizers, and many agricultural products) as Excel
workbooks whose download URLs carry a hash that changes every month. This
wrapper handles that for you:

- Auto-discovers the current Monthly/Annual workbook URLs from the official
  [Commodity Markets page](https://www.worldbank.org/en/research/commodity-markets),
  so there are no hardcoded links that break every month.
- Parses the awkward multi-row-header sheets into tidy `pandas` DataFrames (long
  or wide), detecting the units row automatically.
- Caches the raw workbook on disk (24 h TTL) so repeat calls are fast.
- Exposes commodity metadata (name and unit) and filters by commodity name and
  date range.
- Cleans the World Bank's "not available" tokens (`…`, `..`) to `NaN`.

No API key required; the data is public.

## Install

With [uv](https://docs.astral.sh/uv/) (recommended):

```bash
uv sync
```

Or with pip:

```bash
pip install .
```

Requires Python 3.10+.

## Usage

```python
from worldbank_commodities import WorldBankCommodities

wb = WorldBankCommodities()

# All 71 commodities + their units
wb.list_commodities()

# Tidy long DataFrame: date, commodity, price, unit
wb.get_prices(freq="monthly")

# Just crude oil + European gas since 2000, wide (one column per commodity)
wb.get_prices(
    freq="monthly",
    commodities=["Crude oil, Brent", "Natural gas, Europe"],
    start="2000-01",
    wide=True,
)

# Annual nominal or real (deflated) prices
wb.get_prices(freq="annual")  # nominal
wb.get_prices(freq="annual_real")  # real

# One-liner to CSV
wb.to_csv("brent.csv", freq="monthly", commodities=["Crude oil, Brent"], wide=True)

# Incremental update: only append observations newer than what's already saved.
# First run writes the full history; later runs just tack on the new month(s).
wb.update_csv("commodities_monthly.csv", freq="monthly")
```

Commodity matching is case-insensitive and substring-based, so
`commodities=["crude oil"]` returns all four crude-oil series.

## Command line

Installing the package exposes a `worldbank-commodities` console script (you can
also use `python -m worldbank_commodities`):

```bash
# List every commodity and its unit
worldbank-commodities --list

# Extract everything to a CSV
worldbank-commodities --freq monthly --out prices.csv

# Filtered + wide
worldbank-commodities --freq monthly \
    --commodity "Crude oil, Brent" --start 2010-01 --wide --out brent.csv

# Incremental: append only new observations to an existing long CSV
worldbank-commodities --freq monthly --update --out commodities_monthly.csv
```

## Incremental updates

`update_csv()` (CLI: `--update`) keeps a long-format CSV current without
rewriting the whole file each run:

- First run (file missing) writes the full extract.
- Later runs read what's already saved and upsert on `(commodity, date)`: they
  append new observations and overwrite any values the World Bank has since
  revised. That covers newer months for commodities already present and
  commodities that were not extracted before.
- If nothing changed, the file is left untouched and an empty frame is returned.

```python
new_rows = wb.update_csv("commodities_monthly.csv", freq="monthly")
print(f"added {len(new_rows)} observations")
```

This works on the tidy long format (`[date, commodity, price, unit]`); wide CSVs
are not supported for incremental merging.

### Just the delta, in memory

If you keep your data somewhere other than a CSV, `new_observations()` is the
file-free building block. Give it what you already have (a long DataFrame or a
long-CSV path) and it returns only the rows you are missing: newer dates for
commodities you track, plus every row of commodities you have never extracted.

```python
have = my_store.load()  # any long DataFrame with [date, commodity, price]
missing = wb.new_observations(have, freq="monthly")
my_store.append(missing)

# Strictly-new rows only (ignore World Bank back-revisions):
missing = wb.new_observations(have, freq="monthly", include_revisions=False)
```

See [`examples/incremental.py`](examples/incremental.py) for a runnable,
commented walkthrough (`uv run python examples/incremental.py`).

## Coverage

71 monthly series back to 1960, updated monthly. Groups include:

| Group | Examples |
|---|---|
| Energy | Crude oil (average/Brent/Dubai/WTI), coal, natural gas (US/Europe/LNG Japan) |
| Metals & precious | Aluminum, copper, iron ore, nickel, zinc, tin, lead, gold, silver, platinum |
| Fertilizers | Phosphate rock, DAP, TSP, urea, potassium chloride |
| Agriculture | Grains, vegetable oils & oilseeds, cocoa/coffee/tea, meat, sugar, cotton, rubber, timber |

Series flagged `**` by the World Bank have methodology/source breaks; see the
`Description` sheet in the source workbook.

## Development

Managed with [uv](https://docs.astral.sh/uv/). The package lives under a `src/`
layout (`src/worldbank_commodities/`) and tests under `tests/`.

```bash
uv sync                     # create .venv and install deps (dev + typing groups)
uv run ruff check .         # lint
uv run ruff format .        # format
uv run mypy                 # strict type checking
uv run pytest               # tests + coverage (network-mocked, no downloads)
```

Full quality gate (mirrors CI):

```bash
uv run ruff check . && uv run ruff format --check .
uv run codespell src tests README.md CHANGELOG.md
uv run deptry src
uv run interrogate -c pyproject.toml src tests   # docstring coverage >= 95%
uv run mypy
uv run pytest
```

[pre-commit](https://pre-commit.com/) runs ruff, codespell, and mypy on every
commit:

```bash
uv run pre-commit install       # one-time, enables the git hook
uv run pre-commit run --all-files
```

CI (`.github/workflows/ci.yml`) runs the same gate on every push and pull
request.

### Build and publish

Build the sdist and wheel with uv:

```bash
uv build
```

Publishing a GitHub release triggers `.github/workflows/publish.yml`, which runs
`uv build` and `uv publish` to PyPI using Trusted Publishing, so no API token is
stored in the repo. To publish by hand instead, run `uv publish` with your own
credentials.

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release notes (Keep a Changelog format).

## Citation

If you use this wrapper in your work, please cite it (see
[CITATION.cff](CITATION.cff); GitHub renders a "Cite this repository" button):

> Morão, H. (2026). *worldbank-commodities* (v0.1.0) [Software].
> https://github.com/hmorao95/worldbank-commodities

Please also credit the underlying data source, the World Bank Commodity Price
Data (The Pink Sheet).

## Data source & license

Data © The World Bank, published under
[CC BY 4.0](https://datacatalog.worldbank.org/public-licenses#cc-by).
Source: <https://www.worldbank.org/en/research/commodity-markets>.

This wrapper code is released under the MIT License.
