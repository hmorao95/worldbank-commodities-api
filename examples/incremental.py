"""Demonstrate incremental extraction with ``new_observations``.

Run it (real network call to the World Bank; the workbook is cached afterwards):

    uv run python examples/incremental.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd

from worldbank_commodities import WorldBankCommodities

wb = WorldBankCommodities()

# Pull the full monthly extract once; every scenario below pretends we only
# "already have" some subset of it, then asks what is still missing.
full = wb.get_prices("monthly")
print(f"Full extract: {len(full):,} rows, {full['commodity'].nunique()} commodities\n")

# --- 1) Already up to date -------------------------------------------------- #
# We hand it the entire dataset, so there is nothing newer to fetch.
missing = wb.new_observations(full, freq="monthly")
print(f"[1] have everything         -> {len(missing)} missing (expect 0)")

# --- 2) Missing the latest few months --------------------------------------- #
# Keep only rows up to the 4th-from-last date, i.e. drop the last 3 months.
cutoff = full["date"].sort_values().unique()[-4]
have = full[full["date"] <= cutoff]
# Only the newer dates come back — for the commodities we already track.
missing = wb.new_observations(have, freq="monthly")
newer_dates = sorted(d.date() for d in missing["date"].unique())
print(f"[2] missing last 3 months   -> {len(missing)} rows, dates {newer_dates}")

# --- 3) A commodity we never extracted -------------------------------------- #
# Drop "Gold" entirely; an unseen variable should return its whole history.
have_no_gold = full[full["commodity"] != "Gold"]
missing = wb.new_observations(have_no_gold, freq="monthly")
print(
    f"[3] never extracted 'Gold'  -> {len(missing)} rows, "
    f"commodities {sorted(missing['commodity'].unique())}"
)

# --- 4) A value the World Bank later revised -------------------------------- #
# Corrupt one stored price to simulate a revision. include_revisions decides
# whether that changed-but-not-new row is surfaced.
stale = full.copy()
stale.loc[stale.index[-1], "price"] = 99999.0
with_rev = wb.new_observations(stale, freq="monthly")  # default: catch revisions
without_rev = wb.new_observations(stale, freq="monthly", include_revisions=False)
print(f"[4] one revised value       -> with={len(with_rev)} without={len(without_rev)}")

# --- 5) Existing data given as a CSV path ----------------------------------- #
# new_observations also accepts a path to a long-format CSV, not just a frame.
tmp = Path(tempfile.gettempdir()) / "have_partial.csv"
have.to_csv(tmp, index=False)
missing = wb.new_observations(tmp, freq="monthly")
print(f"[5] existing as CSV path    -> {len(missing)} missing")
tmp.unlink()  # clean up the temp file

# Typical real-world loop: fetch only the delta and append it to your store.
delta = wb.new_observations(have, freq="monthly")
updated = pd.concat([have, delta], ignore_index=True)
print(f"\nAppended {len(delta):,} new rows -> store now has {len(updated):,} rows")
