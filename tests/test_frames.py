"""This module tests :mod:`worldbank_commodities.frames`: period bounds, names, tidy shape and numbers."""

from __future__ import annotations  # For postponed evaluation of annotations

import pandas as pd  # For the input series and timestamps
import pytest  # For approximate comparisons and parametrising

from helpers import assert_tidy  # For checking the tidy shape
from worldbank_commodities import frames  # For the helpers under test


def test_to_numeric_maps_na_tokens() -> None:
    """This function checks that known NA sentinels become NaN while real numbers survive."""
    out = frames._to_numeric(pd.Series(["1.5", "…", "..", "n/a", "3"]))
    assert out.tolist()[0] == pytest.approx(1.5)
    assert out.tolist()[4] == pytest.approx(3.0)
    assert out.isna().sum() == 3  # "…", "..", "n/a"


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
    """This function checks that ``_period_end`` returns midnight of the period's last day."""
    assert frames._period_end(value) == pd.Timestamp(expected)


def test_to_tidy_blank_unit_is_na() -> None:
    """This function checks that a blank unit is reported as <NA>; non-numeric values become NaN."""
    long = pd.DataFrame(
        {
            "date": [pd.Timestamp("2020-01-01")],
            "commodity": ["X"],
            "price": ["n/a"],
            "unit": [""],
        }
    )
    tidy = frames._to_tidy(long, dim="commodity")
    assert_tidy(tidy, "commodity")
    assert tidy["unit"].isna().all()
    assert tidy["value"].isna().all()


def test_name_mask_exact_before_substring() -> None:
    """This function checks that ``Tin`` keeps Tin, not Platinum; a partial term still matches as before."""
    names = pd.Series(["Platinum", "Tin", "Energy", "Non-energy"])
    assert names[frames._name_mask(names, ["Tin"])].tolist() == ["Tin"]
    assert names[frames._name_mask(names, ["energy"])].tolist() == ["Energy"]
    assert names[frames._name_mask(names, ["tin"])].tolist() == ["Tin"]
    assert names[frames._name_mask(names, ["inum", "non"])].tolist() == [
        "Platinum",
        "Non-energy",
    ]
