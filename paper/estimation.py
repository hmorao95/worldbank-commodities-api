"""Estimation of the fuel-tax consumption gap from Portuguese series.

Section 4 of the EJOR-targeted paper. The gap estimator is

    G_i = Q*_i - D_i = e*_i + eta_i,

where Q* is potential taxable throughput, D is taxed releases (introductions
for consumption, IC), e* is the diverted volume, and eta collects legal
reduced-rate volume and timing. This script reconstructs the estimator on the
real 2023-2025 series and applies the netting correction.

Series and primary sources (as reported in the annexes of EPCOL (2026); a direct
pull and an independent build of Q* from demand fundamentals are future work):

  * IC of white fuels (gasoline and diesel): ENSE, monthly, converted from
    tonnes to litres with DGEG densities (diesel 0.840, petrol 0.746 kg/L).
  * ISP revenue: Banco de Portugal, series bpstat 88878, net of refunds.
  * Sales: DGEG.

The reconstructed bounds match EPCOL's: an upper bound (IC minus the volume
implied by ISP revenue), a lower bound (4% of sales, a market perception), and
their average. The upper bound equals evasion plus a reduced-rate term, chiefly
the professional-diesel refund that lowers ISP revenue without lowering IC, plus
timing. Netting subtracts that term. This file lives under paper/ and is
excluded from the package quality gate.

Run it with uv, which reads the inline script dependencies below; lint, format
and type-check with Astral's tools:

    uv run paper/estimation.py
    uvx ruff check paper/estimation.py
    uvx ruff format paper/estimation.py
    uvx --with numpy --with matplotlib ty check paper/estimation.py
"""

# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2", "matplotlib>=3.8"]
# ///

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

BLUE = "#0072B2"
VERMILLION = "#D55E00"
GRAY = "#666666"
GRID = "#DDDDDD"

FIGDIR = Path(__file__).resolve().parent / "figures"

YEARS = (2023, 2024, 2025)

# Reconstructed non-declared volume, in million litres (ML). Upper = IC minus
# the ISP-revenue-implied volume; lower = 4% of sales; average = their mean.
# Source: EPCOL (2026), computed from ENSE IC and Banco de Portugal ISP revenue.
UPPER = (457.15, 657.47, 794.72)
LOWER = (304.86, 308.13, 310.99)
AVERAGE = (381.00, 482.80, 552.85)

# Revenue at risk on the average estimate, in million euro (EPCOL 2026).
ISP_LOSS = (169.50, 238.10, 296.46)
VAT_LOSS = (110.12, 144.44, 163.39)


def netted_upper(year_index: int, reduced_rate_ml: float) -> float:
    """Return the upper bound net of an assumed reduced-rate volume.

    The upper bound conflates evasion with the reduced-rate volume (chiefly the
    professional-diesel refund) and timing. Subtracting an estimate of that
    volume gives a corrected upper bound on evasion.

    Args:
        year_index: index into YEARS.
        reduced_rate_ml: assumed reduced-rate volume to net, in ML.

    Returns:
        The corrected upper bound, floored at the perception lower bound.
    """
    corrected = UPPER[year_index] - reduced_rate_ml
    return float(max(corrected, LOWER[year_index]))


def figure_bounds() -> None:
    """Save the gap-estimator bounds over 2023-2025."""
    x = np.array(YEARS)
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    ax.plot(
        x,
        UPPER,
        color=VERMILLION,
        linestyle="--",
        linewidth=2.0,
        marker="o",
        label="Upper bound (IC - ISP-implied)",
    )
    ax.plot(
        x,
        AVERAGE,
        color=BLUE,
        linestyle="-",
        linewidth=2.0,
        marker="o",
        label="Average (calibration input)",
    )
    ax.plot(
        x,
        LOWER,
        color=GRAY,
        linestyle=":",
        linewidth=2.0,
        marker="o",
        label="Lower bound (4% of sales)",
    )
    ax.fill_between(x, LOWER, UPPER, color=BLUE, alpha=0.08)
    ax.set_xticks(list(YEARS))
    ax.set_xlabel("Year")
    ax.set_ylabel("Non-declared volume (ML)")
    ax.set_title("Gap estimator: reconstructed bounds, 2023-2025")
    ax.legend(frameon=False)
    ax.grid(visible=True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIGDIR / "estimation.png", dpi=150)
    fig.savefig(FIGDIR / "estimation.pdf")
    plt.close(fig)


def main() -> None:
    """Print the reconstruction and the netting sensitivity, and save the figure."""
    FIGDIR.mkdir(parents=True, exist_ok=True)

    print("Year | lower | average | upper (ML) | ISP+VAT at risk (M euro)")
    for i, year in enumerate(YEARS):
        loss = ISP_LOSS[i] + VAT_LOSS[i]
        print(
            f"{year} | {LOWER[i]:6.1f} | {AVERAGE[i]:7.1f} | {UPPER[i]:6.1f} "
            f"| {loss:7.1f}"
        )

    total_loss = sum(ISP_LOSS) + sum(VAT_LOSS)
    print(
        f"\nTotal ISP+VAT at risk 2023-2025 (average estimate): {total_loss:.0f} M euro"
    )

    # Netting sensitivity for 2025: how the evasion estimate falls as more of the
    # upper bound is attributed to the professional-diesel refund and timing.
    print("\n2025 netting sensitivity (upper bound = 794.72 ML):")
    print("  reduced-rate netted (ML) | corrected upper (ML) | share of upper netted")
    for reduced in (0.0, 100.0, 200.0, 300.0, 483.7):
        corrected = netted_upper(2, reduced)
        share = 100.0 * reduced / UPPER[2]
        print(f"  {reduced:24.1f} | {corrected:20.1f} | {share:5.1f}%")
    print(
        "  Netting toward the perception floor (311 ML) scales the 2025 revenue "
        "at risk from about 460 to about 260 M euro."
    )

    figure_bounds()
    print(f"\nFigure written to {FIGDIR}")


if __name__ == "__main__":
    main()
