# worldbank-commodities-api

A small, typed Python wrapper around the World Bank "Pink Sheet" (Commodity
Markets) price data. It discovers the current workbook URLs (which change every
month), parses the awkward multi-row-header Excel sheets, and returns tidy
`pandas` DataFrames, with a command-line interface on top.

## Install

```bash
pip install worldbank-commodities-api
```

## Quick example

```python
from worldbank_commodities import WorldBankCommodities

wb = WorldBankCommodities()

# All commodities and their units
wb.list_commodities()

# Tidy long DataFrame: date, mdates, commodity, price, unit
wb.get_prices(freq="monthly")

# Just crude oil, wide, from 2000, straight to a CSV
wb.to_csv(
    "brent.csv",
    freq="monthly",
    commodities="Crude oil, Brent",
    start="2000-01",
    wide=True,
)
```

## Command line

```bash
worldbank-commodities list-commodities
worldbank-commodities to-csv prices.csv --freq monthly
worldbank-commodities get-indices --freq monthly --indices energy
worldbank-commodities --help
```

## Where next

- [Usage](usage.md): frequencies, filtering, wide vs long, percentage changes,
  incremental updates, indices and descriptions.
- [API reference](api.md): the full `WorldBankCommodities` client.

The data is © The World Bank, published under
[CC BY 4.0](https://datacatalog.worldbank.org/public-licenses#cc-by); source:
<https://www.worldbank.org/en/research/commodity-markets>.
