"""Numerical study for the EJOR-targeted paper.

On quantifying and optimizing fuel tax revenue under tax evasion.

This script calibrates the bilevel model in ``model.tex`` to Portuguese
white-fuel data for 2025 and computes, for road diesel and petrol:

  * the evasion response e*(tau, theta) and the implied current enforcement;
  * the evasion-augmented Laffer revenue curve R(tau) and the revenue-maximizing
    rate tau^R;
  * the optimal enforcement effort theta* where the marginal value of
    enforcement meets its marginal cost;
  * the budget-constrained enforcement allocation, current versus optimal, at a
    fixed total enforcement budget.

Calibration source: EPCOL (2026), "Irregularidades operacionais e regulatorias
no Sistema Petrolifero Nacional", 2025 figures (ISP and VAT shares of the retail
price, sales volumes, non-declared volume). Values are illustrative and clearly
flagged as such; the qualitative results are what the study reports. This file
lives under paper/ and is excluded from the package quality gate; it is research
code, not part of the worldbank_commodities package.

Run it with uv, which reads the inline script dependencies below; lint, format
and type-check with Astral's tools:

    uv run paper/numerical_study.py
    uvx ruff check paper/numerical_study.py
    uvx ruff format paper/numerical_study.py
    uvx --with numpy --with matplotlib ty check paper/numerical_study.py
"""

# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2", "matplotlib>=3.8"]
# ///

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

# --------------------------------------------------------------------------- #
# Colorblind-safe palette (Okabe-Ito) with distinct line styles as a secondary
# encoding, so identity survives grayscale printing.
# --------------------------------------------------------------------------- #
BLUE = "#0072B2"
VERMILLION = "#D55E00"
GRAY = "#666666"
GRID = "#DDDDDD"

FIGDIR = Path(__file__).resolve().parent / "figures"


@dataclass(frozen=True)
class Segment:
    """A market segment (a fuel) with its calibrated parameters.

    Attributes:
        name: display name.
        q: potential taxable throughput, in million litres (ML) per year.
        tau: full per-litre tax evaded on the non-declaration channel
            (ISP plus reverse-charge VAT), in euro per litre.
        cost: pre-tax cost price per litre, the per-litre seizure value, in euro.
        k_phi: fine multiple faced by the evader if caught (per evaded tax).
        k_fine: cash fine multiple recovered by the treasury if caught.
        share: current non-declared share of throughput, used to imply the
            current enforcement effort.
    """

    name: str
    q: float
    tau: float
    cost: float
    k_phi: float
    k_fine: float
    share: float


# 2025 calibration from EPCOL (2026). Diesel carries most cross-border
# smuggling (heavy-goods vehicles), so it takes the larger non-declared share.
DIESEL = Segment(
    name="Road diesel",
    q=6231.0,
    tau=0.802,
    cost=0.777,
    k_phi=1.0,
    k_fine=1.0,
    share=0.071,
)
PETROL = Segment(
    name="Petrol",
    q=1925.0,
    tau=0.955,
    cost=0.752,
    k_phi=1.0,
    k_fine=1.0,
    share=0.058,
)

# Enforcement cost kappa(theta) = 0.5 * C * theta**2, in million euro.
# C is set so that the implied current total enforcement spend is about 30 M
# euro, a plausible customs enforcement budget for this activity.
COST_C = 3.95


def ratio(seg: Segment, tau: float) -> float:
    """Return the follower's reward ratio g / (g + phi) at rate ``tau``.

    On the non-declaration channel the saving equals the full tax, g = tau, and
    the per-litre sanction is phi = cost + k_phi * tau (seizure plus fine).

    Args:
        seg: the segment.
        tau: the per-litre tax.

    Returns:
        The ratio g / (g + phi), in [0, 1).
    """
    phi = seg.cost + seg.k_phi * tau
    return tau / (tau + phi)


def evasion_ml(seg: Segment, tau: float, theta: float) -> float:
    """Return the best-response evaded volume e*(tau, theta), in ML.

    With detection p(e, theta) = theta * e / Q, the interior first-order
    condition gives e* = (Q / (2 theta)) * g / (g + phi), capped at [0, Q].

    Args:
        seg: the segment.
        tau: the per-litre tax.
        theta: enforcement effort.

    Returns:
        The evaded volume in million litres.
    """
    e = seg.q * ratio(seg, tau) / (2.0 * theta)
    return float(np.clip(e, 0.0, seg.q))


def implied_theta(seg: Segment) -> float:
    """Return the current enforcement effort implied by the observed share.

    Inverts e*/Q = ratio / (2 theta) at the current tax and non-declared share.

    Args:
        seg: the segment.

    Returns:
        The implied current enforcement effort theta0.
    """
    return ratio(seg, seg.tau) / (2.0 * seg.share)


def revenue(seg: Segment, tau: float, theta: float) -> float:
    """Return expected net fiscal revenue R(tau, theta), in million euro.

    R = tau (Q - e*) + p* rho e* - 0.5 C theta**2, with p* = ratio / 2 the
    detection probability at the optimum and rho = (1 + k_fine) tau the
    per-detected-litre recovery.

    Args:
        seg: the segment.
        tau: the per-litre tax.
        theta: enforcement effort.

    Returns:
        Expected net fiscal revenue in million euro.
    """
    e = evasion_ml(seg, tau, theta)
    p_star = ratio(seg, tau) / 2.0
    rho = (1.0 + seg.k_fine) * tau
    collection = tau * (seg.q - e)
    recovery = p_star * rho * e
    enforcement = 0.5 * COST_C * theta**2
    return collection + recovery - enforcement


def revenue_at_risk(seg: Segment) -> tuple[float, float]:
    """Return gross and net revenue at risk in the segment, in million euro.

    Gross is the tax on the evaded volume, ``tau * e*``. Net subtracts the
    expected recovery on detected evasion, ``p* rho e*``.

    Args:
        seg: the segment.

    Returns:
        A tuple ``(gross, net)`` in million euro.
    """
    theta0 = implied_theta(seg)
    e = evasion_ml(seg, seg.tau, theta0)
    p_star = ratio(seg, seg.tau) / 2.0
    rho = (1.0 + seg.k_fine) * seg.tau
    gross = seg.tau * e
    net = gross - p_star * rho * e
    return gross, net


def mve(seg: Segment, theta: float) -> float:
    """Return the marginal value of enforcement dR/dtheta gross of cost.

    With e* = A / theta and A = Q ratio / 2, the gross marginal revenue of
    enforcement is A (tau - p* rho) / theta**2.

    Args:
        seg: the segment.
        theta: enforcement effort.

    Returns:
        The gross marginal value of enforcement, in million euro per unit theta.
    """
    a = seg.q * ratio(seg, seg.tau) / 2.0
    p_star = ratio(seg, seg.tau) / 2.0
    rho = (1.0 + seg.k_fine) * seg.tau
    net_at_risk = seg.tau - p_star * rho
    return a * net_at_risk / theta**2


def optimal_theta_unconstrained(seg: Segment) -> float:
    """Return theta* solving MVE(theta) = C theta (marginal cost).

    Closed form: theta* = (A (tau - p* rho) / C) ** (1/3).

    Args:
        seg: the segment.

    Returns:
        The unconstrained optimal enforcement effort.
    """
    a = seg.q * ratio(seg, seg.tau) / 2.0
    p_star = ratio(seg, seg.tau) / 2.0
    rho = (1.0 + seg.k_fine) * seg.tau
    net_at_risk = seg.tau - p_star * rho
    return (a * net_at_risk / COST_C) ** (1.0 / 3.0)


def allocate_budget(segs: list[Segment], budget: float) -> dict[str, float]:
    """Return the optimal enforcement allocation at a fixed total budget.

    The water-filling optimum sets theta_i proportional to
    [A_i (tau_i - p*_i rho_i)] ** (1/3); the scale meets the budget
    0.5 C sum(theta_i**2) = budget.

    Args:
        segs: the segments.
        budget: total enforcement budget in million euro.

    Returns:
        A mapping from segment name to its optimal effort.
    """
    weights = []
    for seg in segs:
        a = seg.q * ratio(seg, seg.tau) / 2.0
        p_star = ratio(seg, seg.tau) / 2.0
        rho = (1.0 + seg.k_fine) * seg.tau
        weights.append((a * (seg.tau - p_star * rho)) ** (1.0 / 3.0))
    w = np.array(weights)
    scale = np.sqrt(2.0 * budget / (COST_C * float(np.sum(w**2))))
    return {seg.name: float(scale * w[i]) for i, seg in enumerate(segs)}


def print_calibration_table() -> None:
    """Print the full calibration parameter table for both segments.

    Groups the parameters into data-sourced, assumed, and derived, and prints
    the per-segment values used everywhere else in the study.
    """
    segs = [DIESEL, PETROL]
    d, p = segs

    def line(sym: str, meaning: str, dv: str, pv: str, note: str) -> None:
        """Print one formatted row.

        Args:
            sym: parameter symbol.
            meaning: short description.
            dv: diesel value as text.
            pv: petrol value as text.
            note: unit and source.
        """
        print(f"{sym:8s} {meaning:32s} {dv:>10s} {pv:>10s}  {note}")

    print("\nCalibration parameters (diesel | petrol):")
    line("symbol", "meaning", "diesel", "petrol", "unit / source")
    line("Q", "potential throughput", f"{d.q:.0f}", f"{p.q:.0f}", "ML/yr; EPCOL")
    line(
        "tau",
        "full tax evaded (ISP+VAT)",
        f"{d.tau:.3f}",
        f"{p.tau:.3f}",
        "EUR/L; EPCOL 2025",
    )
    line(
        "s",
        "cost price = seizure value",
        f"{d.cost:.3f}",
        f"{p.cost:.3f}",
        "EUR/L; EPCOL 2025",
    )
    line(
        "share",
        "non-declared share (target)",
        f"{d.share:.3f}",
        f"{p.share:.3f}",
        "EPCOL average",
    )
    line("k_phi", "evader fine multiple", f"{d.k_phi:.1f}", f"{p.k_phi:.1f}", "assumed")
    line(
        "k_F", "treasury fine multiple", f"{d.k_fine:.1f}", f"{p.k_fine:.1f}", "assumed"
    )
    line(
        "C",
        "enforcement cost coefficient",
        f"{COST_C:.2f}",
        f"{COST_C:.2f}",
        "M EUR; ~30 M budget",
    )
    print("  derived:")
    line("g", "per-litre saving (= tau)", f"{d.tau:.3f}", f"{p.tau:.3f}", "EUR/L")
    line(
        "phi",
        "sanction s + k_phi*tau",
        f"{d.cost + d.k_phi * d.tau:.3f}",
        f"{p.cost + p.k_phi * p.tau:.3f}",
        "EUR/L",
    )
    line(
        "rho",
        "recovery (1+k_F)*tau",
        f"{(1 + d.k_fine) * d.tau:.3f}",
        f"{(1 + p.k_fine) * p.tau:.3f}",
        "EUR/L",
    )
    line(
        "g/(g+phi)",
        "reward ratio",
        f"{ratio(d, d.tau):.3f}",
        f"{ratio(p, p.tau):.3f}",
        "-",
    )
    line(
        "theta0",
        "implied current effort",
        f"{implied_theta(d):.3f}",
        f"{implied_theta(p):.3f}",
        "-",
    )
    line("e*", "evaded volume", f"{d.share * d.q:.1f}", f"{p.share * p.q:.1f}", "ML/yr")
    line(
        "p*",
        "detection prob at optimum",
        f"{ratio(d, d.tau) / 2:.3f}",
        f"{ratio(p, p.tau) / 2:.3f}",
        "-",
    )
    budget = sum(0.5 * COST_C * implied_theta(s) ** 2 for s in segs)
    print(
        f"  aggregate enforcement budget B = 0.5*C*sum(theta0^2) = {budget:.1f} M EUR"
    )


def _style_axes(ax: plt.Axes) -> None:
    """Apply a recessive grid and clean spines to an axis.

    Args:
        ax: the axis to style.
    """
    ax.grid(visible=True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def figure_revenue_gap(grid: np.ndarray) -> None:
    """Save the revenue-at-risk figure for diesel: compliance minus actual.

    Plots full-compliance revenue ``tau * Q`` against net revenue under evasion
    ``R(tau, theta0)``; the shaded gap is the revenue at risk, which widens with
    the rate. Under this calibration revenue rises across the plausible range,
    so the interior Laffer peak lies beyond it.

    Args:
        grid: tax-rate grid.
    """
    seg = DIESEL
    theta0 = implied_theta(seg)
    compliance = grid * seg.q
    actual = np.array([revenue(seg, float(t), theta0) for t in grid])
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    ax.plot(
        grid,
        compliance,
        color=GRAY,
        linestyle="--",
        linewidth=2.0,
        label="Full-compliance revenue (tau x Q)",
    )
    ax.plot(grid, actual, color=BLUE, linewidth=2.0, label="Net revenue under evasion")
    ax.fill_between(grid, actual, compliance, color=BLUE, alpha=0.12)
    ax.axvline(
        seg.tau, color=VERMILLION, linestyle=":", linewidth=1.0, label="Current rate"
    )
    ax.set_xlabel("Per-litre tax evaded on non-declaration, tau (euro/litre)")
    ax.set_ylabel("Million euro")
    ax.set_title("Revenue at risk widens with the tax (road diesel)")
    ax.legend(frameon=False)
    _style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "revenue-gap.png", dpi=150)
    fig.savefig(FIGDIR / "revenue-gap.pdf")
    plt.close(fig)


def figure_evasion(grid: np.ndarray) -> None:
    """Save the evasion-share response to the tax rate.

    Args:
        grid: tax-rate grid.
    """
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    for seg, color, ls in ((DIESEL, BLUE, "-"), (PETROL, VERMILLION, "--")):
        theta0 = implied_theta(seg)
        share = [100.0 * evasion_ml(seg, float(t), theta0) / seg.q for t in grid]
        ax.plot(grid, share, color=color, linestyle=ls, linewidth=2.0, label=seg.name)
        ax.plot([seg.tau], [100.0 * seg.share], marker="o", color=color)
    ax.set_xlabel("Per-litre tax evaded on non-declaration, tau (euro/litre)")
    ax.set_ylabel("Non-declared share of throughput (%)")
    ax.set_title("Evasion rises with the tax (dots = current calibration)")
    ax.legend(frameon=False)
    _style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "evasion-response.png", dpi=150)
    fig.savefig(FIGDIR / "evasion-response.pdf")
    plt.close(fig)


def figure_enforcement() -> None:
    """Save the enforcement optimum for diesel: MVE meets marginal cost."""
    seg = DIESEL
    theta0 = implied_theta(seg)
    t_opt = optimal_theta_unconstrained(seg)
    grid = np.linspace(0.6 * min(theta0, t_opt), 1.4 * max(theta0, t_opt), 200)
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    ax.plot(
        grid,
        [mve(seg, float(t)) for t in grid],
        color=BLUE,
        linewidth=2.0,
        label="Marginal value of enforcement",
    )
    ax.plot(
        grid,
        COST_C * grid,
        color=GRAY,
        linestyle="--",
        linewidth=2.0,
        label="Marginal enforcement cost",
    )
    ax.axvline(
        theta0, color=VERMILLION, linestyle=":", linewidth=1.0, label="Current effort"
    )
    ax.plot([t_opt], [COST_C * t_opt], marker="o", color=BLUE)
    ax.set_xlabel("Enforcement effort, theta")
    ax.set_ylabel("Million euro per unit of theta")
    ax.set_title("Optimal enforcement for diesel: MVE = marginal cost")
    ax.legend(frameon=False)
    _style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "enforcement.png", dpi=150)
    fig.savefig(FIGDIR / "enforcement.pdf")
    plt.close(fig)


def figure_allocation(budget: float, optimal: dict[str, float]) -> None:
    """Save current-versus-optimal enforcement effort at a fixed budget.

    Args:
        budget: the total enforcement budget in million euro.
        optimal: the optimal allocation from ``allocate_budget``.
    """
    segs = [DIESEL, PETROL]
    names = [s.name for s in segs]
    current = [implied_theta(s) for s in segs]
    opt = [optimal[s.name] for s in segs]
    x = np.arange(len(names))
    width = 0.36
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    ax.bar(x - width / 2, current, width, color=GRAY, label="Current allocation")
    ax.bar(x + width / 2, opt, width, color=BLUE, label="Optimal allocation")
    ax.set_xticks(x)
    ax.set_xticklabels(names)
    ax.set_ylabel("Enforcement effort, theta")
    ax.set_title(f"Reallocating a fixed {budget:.0f} M euro enforcement budget")
    ax.legend(frameon=False)
    _style_axes(ax)
    fig.tight_layout()
    fig.savefig(FIGDIR / "allocation.png", dpi=150)
    fig.savefig(FIGDIR / "allocation.pdf")
    plt.close(fig)


def main() -> None:
    """Run the calibration, print the results table, and save the figures."""
    FIGDIR.mkdir(parents=True, exist_ok=True)
    segs = [DIESEL, PETROL]
    grid = np.linspace(0.05, 1.6, 400)

    print_calibration_table()

    print("Segment | theta0 | e* (ML) | R current | gross risk | net risk (M euro)")
    for seg in segs:
        theta0 = implied_theta(seg)
        e_now = evasion_ml(seg, seg.tau, theta0)
        r_now = revenue(seg, seg.tau, theta0)
        gross, net = revenue_at_risk(seg)
        print(
            f"{seg.name:11s} | {theta0:5.3f} | {e_now:7.1f} | {r_now:9.1f} "
            f"| {gross:9.1f} | {net:8.1f}"
        )

    totals = [revenue_at_risk(seg) for seg in segs]
    gross_loss = sum(g for g, _ in totals)
    net_loss = sum(n for _, n in totals)
    r_end = revenue(DIESEL, float(grid[-1]), implied_theta(DIESEL))
    r_mid = revenue(DIESEL, float(grid[len(grid) // 2]), implied_theta(DIESEL))
    monotone = "rising" if r_end > r_mid else "peaked"
    print(
        f"\nRevenue at risk 2025: gross {gross_loss:.0f} M euro, net {net_loss:.0f} M euro"
    )
    print(f"Diesel revenue is {monotone} across the plausible range (peak beyond it)")

    budget = sum(0.5 * COST_C * implied_theta(seg) ** 2 for seg in segs)
    optimal = allocate_budget(segs, budget)
    r_current = sum(revenue(seg, seg.tau, implied_theta(seg)) for seg in segs)
    r_optimal = sum(revenue(seg, seg.tau, optimal[seg.name]) for seg in segs)
    print(f"\nFixed enforcement budget: {budget:.1f} M euro")
    for seg in segs:
        print(
            f"  {seg.name:11s}: theta0 {implied_theta(seg):5.3f} "
            f"-> theta* {optimal[seg.name]:5.3f}"
        )
    print(
        f"  Revenue from reallocation: {r_current:.1f} -> {r_optimal:.1f} "
        f"(+{r_optimal - r_current:.1f}) M euro"
    )

    figure_revenue_gap(grid)
    figure_evasion(grid)
    figure_enforcement()
    figure_allocation(budget, optimal)
    print(f"\nFigures written to {FIGDIR}")


if __name__ == "__main__":
    main()
