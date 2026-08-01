# Usage

Create one client and reuse it; it caches the downloaded workbook on disk and
parsed frames in memory.

```python
from worldbank_commodities import WorldBankCommodities

wb = WorldBankCommodities()
```

## Frequencies

`freq` selects the dataset:

| `freq` | Dataset |
|---|---|
| `monthly` | Nominal, monthly (1960 to present) |
| `annual` | Nominal, annual |
| `annual_real` | Real (inflation-adjusted), annual |

```python
wb.get_prices(freq="annual_real")  # deflated annual prices
```

## Filtering and shape

`commodities` is a case-insensitive substring filter; a single name may be a
plain string. `start`/`end` bound the dates (inclusive). `wide=True` pivots to
one column per commodity.

```python
wb.get_prices(
    freq="monthly",
    commodities=["Crude oil, Brent", "Natural gas, Europe"],
    start="2000-01",
    end="2024-12",
    wide=True,
)
```

The long output has columns `date, commodity, price, unit`, plus a Stata-style
`mdates` id (e.g. `1960m1`) for the monthly frequency.

## Percentage changes

```python
wb.get_prices(freq="monthly", change="mom")  # month-over-month %
wb.get_prices(freq="monthly", change="yoy")  # year-over-year %
```

## Export

```python
wb.to_csv("prices.csv", freq="monthly")
wb.to_excel("prices.xlsx", freq="monthly")
wb.to_parquet("prices.parquet", freq="monthly")
wb.to_json("prices.json", freq="monthly")
```

## Incremental updates

`update_csv` keeps a long CSV current, upserting on `(commodity, date)` so it
appends new months and overwrites values the World Bank later revises.
`new_observations` is the file-free version, returning only the rows missing
from what you already have (a DataFrame or a CSV path).

```python
wb.update_csv("commodities_monthly.csv", freq="monthly")

missing = wb.new_observations(existing_frame, freq="monthly")
```

## Indices and descriptions

```python
wb.list_indices()                      # index names
wb.get_indices(freq="monthly", indices="energy")  # base 2010=100
wb.describe()                          # per-commodity definitions
```
