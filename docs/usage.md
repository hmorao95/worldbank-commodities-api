# Usage

Create one client and reuse it; it caches the downloaded workbook on disk and
parsed frames in memory.

```python
from worldbank_commodities import WorldBankCommodities

wb = WorldBankCommodities()
```

The workbook cache lives in `~/.cache/worldbank_commodities` by default (the
`DEFAULT_CACHE_DIR` sentinel, resolved when the client is built). Pass
`cache_dir="some/dir"` to put it elsewhere, or `cache_dir=None` to turn the
on-disk cache off.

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

`commodities` is a case-insensitive filter; a single name may be a plain
string. A full series name keeps just that series (`"Tin"` is not also
Platinum); any other term matches as a substring (`"crude oil"` keeps all four
crude-oil series). `start`/`end` bound the dates (inclusive). `wide=True`
pivots to one column per commodity.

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

## Tidy output and polars

Both are opt-in; the default frames above never change. `tidy=True` (on
`get_prices`, `get_indices`, the writers and `update_csv`/`new_observations`;
`--tidy` on the CLI) returns exactly `date` (period start), `commodity` (the
workbook's series name, or `index` for `get_indices`), `value` (float64) and
`unit` (`<NA>` when blank), sorted by name then date. It cannot be combined with
`wide`.

```python
wb.get_prices(freq="monthly", commodities="crude oil", tidy=True)
wb.get_prices(freq="monthly", tidy=True, as_polars=True)  # polars.DataFrame
```

`as_polars=True` needs the optional extra: `pip install "worldbank-commodities[polars]"`.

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
wb.to_parquet("tidy.parquet", freq="monthly", tidy=True)
wb.to_json("prices.json", freq="monthly")
```

## Incremental updates

`update_csv` keeps a long CSV current, upserting on `(commodity, date)` so it
appends new months and overwrites values the World Bank later revises.
`new_observations` is the file-free version, returning only the rows missing
from what you already have (a DataFrame or a CSV path).

```python
wb.update_csv("commodities_monthly.csv", freq="monthly")
wb.update_csv("commodities_tidy.csv", freq="monthly", tidy=True)  # tidy file

missing = wb.new_observations(existing_frame, freq="monthly")
```

## Indices and descriptions

```python
wb.list_indices()  # index names
wb.get_indices(freq="monthly", indices="energy")  # base 2010=100
wb.describe()  # per-commodity definitions
```

## Retries

The page scrape and the workbook download retry HTTP 429, 500, 502, 503 and
504, connection errors and timeouts, waiting about 1s, 2s, 4s and 8s (jittered,
at most 30s each) or a numeric `Retry-After` on 429/503, for up to five
attempts. Other 4xx answers are never retried; exhausted retries raise the same
error as before. Each retry is logged at `WARNING`. `max_retries=0` turns
retries off, for example when a `session` you pass in already retries:

```python
wb = WorldBankCommodities(max_retries=0)
```

## Logging

The library logs to the `worldbank_commodities` logger and stays silent until
you attach a handler. The landing-page scrape and each workbook download (URL,
HTTP status, timing) and every cache hit or expiry go out at `DEBUG`; one
summary line per download, parsed sheet, export or incremental update goes out
at `INFO`. The World Bank files need no key, so there is nothing to redact.

```python
import logging

logging.basicConfig(format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("worldbank_commodities").setLevel(logging.INFO)
```

On the command line, two flags work with any command (before or after it):

```bash
# Colored log lines on stderr; stdout keeps only the command's output
worldbank-commodities get-prices --commodities "Crude oil, Brent" --log-level info

# Also append a full DEBUG log with timestamps (bare names go to outputs/)
worldbank-commodities update-csv prices.csv --freq monthly --log-file wb.log
```

`--log-level` takes `debug`, `info`, `warning` (the default, which keeps the
CLI quiet) or `error`. When a command fails, the short error is printed as before
and the full traceback goes to the log (visible with `--log-level debug`, always
kept in `--log-file`).
