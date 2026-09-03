"""Dynamic extension of the fuel-tax-evasion model.

On quantifying and optimizing fuel tax revenue under tax evasion.

The static model in ``numerical_study.py`` sets enforcement once. Here the
authority solves a discounted dynamic program: the diverted volume ``e`` is a
sticky state (evasion capacity adjusts partially each period), enforcement
``theta`` is the control, and a Markov throughput shock ``omega`` moves the base
at risk. Enforcement then has two returns: the within-period recovery on detected
volume, and the deterrence value of leaving a smaller diverted state to the next
period. The dynamic optimum therefore enforces more than the myopic rule.

State:   (e_prev, omega), the inherited diverted volume and a 3-state Markov
         throughput shock.
Control: theta >= 0.
Adjustment: this period's diverted volume responds to this period's enforcement,
         partially, from the inherited level,
         e = (1 - lam) e_prev + lam * e_target(theta, omega),
         e_target(theta, omega) = (omega Qbar / (2 theta)) r,
         so higher theta deters within the period (lam = 1 is the static model)
         and e carries to the next period (the persistence).
Payoff:  pi(e, theta, omega) = tau (omega Qbar - e) + p rho e - 0.5 C theta^2,
         p = clip(theta e / (omega Qbar), 0, 1),  rho = (1 + k_F) tau.
Bellman: W(e_prev, omega) = max_theta pi(e, theta, omega)
                            + beta E[W(e, omega') | omega], e as above.

Calibration: the 2025 road-diesel segment of EPCOL (2026), identical to the
static study; the dynamic parameters (beta, lam, the shock) are stated and
varied. Values are illustrative. Research code, outside the package gate.

Run it with uv, which reads the inline script dependencies below; lint, format
and type-check with Astral's tools:

    uv run paper/dynamic_study.py
    uvx ruff check paper/dynamic_study.py
    uvx ruff format paper/dynamic_study.py
    uvx --with numpy --with matplotlib ty check paper/dynamic_study.py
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

# --- 2025 road-diesel calibration (identical to numerical_study.py) --------- #
QBAR = 6231.0  # potential throughput, ML/yr
TAU = 0.802  # full tax evaded (ISP + reverse-charge VAT), euro/L
COST = 0.777  # pre-tax cost price = seizure value, euro/L
K_PHI = 1.0  # evader fine multiple (RGIT art. 114 lower bound)
K_FINE = 1.0  # treasury fine multiple
COST_C = 3.95  # enforcement cost coefficient, M euro

PHI = COST + K_PHI * TAU  # sanction if detected
RHO = (1.0 + K_FINE) * TAU  # recovery if detected
R = TAU / (TAU + PHI)  # reward ratio g / (g + phi)

# --- dynamic parameters ----------------------------------------------------- #
BETA = 0.95  # annual discount factor
LAM = 0.5  # evasion adjustment speed (lam = 1 recovers the static jump model)
# Throughput shock: seasonal/annual base variation, persistent Markov chain.
OMEGA = np.array([0.9, 1.0, 1.1])
PI_MAT = np.array(
    [
        [0.80, 0.15, 0.05],
        [0.15, 0.70, 0.15],
        [0.05, 0.15, 0.80],
    ]
)

E_MAX = 0.20 * QBAR  # evasion never exceeds ~20% of throughput here
NE = 161
NTHETA = 241
EGRID = np.linspace(0.0, E_MAX, NE)
THETAGRID = np.linspace(0.3, 12.0, NTHETA)


def e_target(theta: np.ndarray, omega: float) -> np.ndarray:
    """Static best-response diverted volume the evader adjusts toward, in ML."""
    q = omega * QBAR
    return np.clip(q * R / (2.0 * theta), 0.0, q)


def _grids() -> tuple[np.ndarray, np.ndarray]:
    """Return (e_curr, payoff) on the (e_prev, theta, omega) grid.

    ``e_curr`` is this period's diverted volume after partial adjustment to the
    chosen theta; it is both the payoff argument and the next state.
    """
    etgt = np.stack([e_target(THETAGRID, om) for om in OMEGA], axis=1)  # (NTHETA,3)
    e_curr = (1.0 - LAM) * EGRID[:, None, None] + LAM * etgt[
        None, :, :
    ]  # (NE,NTHETA,3)
    q = OMEGA[None, None, :] * QBAR
    th = THETAGRID[None, :, None]
    p = np.clip(th * e_curr / q, 0.0, 1.0)
    payoff = TAU * (q - e_curr) + p * RHO * e_curr - 0.5 * COST_C * th**2
    return e_curr, payoff


def solve_dynamic(
    tol: float = 1e-7, max_iter: int = 6000
) -> tuple[np.ndarray, np.ndarray]:
    """Value-iterate the Bellman equation; return (W, policy) on (e_prev, omega)."""
    e_curr, payoff = _grids()
    w = np.zeros((NE, OMEGA.size))
    policy = np.zeros((NE, OMEGA.size))
    for _ in range(max_iter):
        ew = w @ PI_MAT.T  # (NE,3): expected next value by current omega
        w_new = np.empty_like(w)
        for k in range(OMEGA.size):
            cont = np.interp(e_curr[:, :, k].ravel(), EGRID, ew[:, k]).reshape(
                NE, NTHETA
            )
            total = payoff[:, :, k] + BETA * cont
            j = np.argmax(total, axis=1)
            w_new[:, k] = total[np.arange(NE), j]
            policy[:, k] = THETAGRID[j]
        if np.max(np.abs(w_new - w)) < tol:
            return w_new, policy
        w = w_new
    return w, policy


def myopic_policy() -> np.ndarray:
    """Return the myopic (beta = 0) enforcement policy on (e_prev, omega)."""
    _, payoff = _grids()
    policy = np.zeros((NE, OMEGA.size))
    for k in range(OMEGA.size):
        policy[:, k] = THETAGRID[np.argmax(payoff[:, :, k], axis=1)]
    return policy


def evaluate_policy(
    policy: np.ndarray, tol: float = 1e-8, max_iter: int = 8000
) -> np.ndarray:
    """Policy evaluation: value of following ``policy`` forever, on (e_prev, omega)."""
    w = np.zeros((NE, OMEGA.size))
    for _ in range(max_iter):
        ew = w @ PI_MAT.T
        w_new = np.empty_like(w)
        for k, om in enumerate(OMEGA):
            q = om * QBAR
            th = policy[:, k]
            e_curr = (1.0 - LAM) * EGRID + LAM * np.clip(q * R / (2.0 * th), 0.0, q)
            p = np.clip(th * e_curr / q, 0.0, 1.0)
            pay = TAU * (q - e_curr) + p * RHO * e_curr - 0.5 * COST_C * th**2
            cont = np.interp(e_curr, EGRID, ew[:, k])
            w_new[:, k] = pay + BETA * cont
        if np.max(np.abs(w_new - w)) < tol:
            return w_new
        w = w_new
    return w


def steady_evasion(policy: np.ndarray, omega_idx: int, iters: int = 3000) -> float:
    """Fixed-point diverted share e/Q under ``policy`` at a fixed omega."""
    om = OMEGA[omega_idx]
    q = om * QBAR
    e = 0.07 * QBAR
    for _ in range(iters):
        th = float(np.interp(e, EGRID, policy[:, omega_idx]))
        e = (1.0 - LAM) * e + LAM * min(q * R / (2.0 * th), q)
    return e / q


def static_theta() -> float:
    """Closed-form static optimum theta* from the paper (road diesel)."""
    a = QBAR * R / 2.0
    p_star = R / 2.0
    return (a * (TAU - p_star * RHO) / COST_C) ** (1.0 / 3.0)


def figure_policy(dyn: np.ndarray, myo: np.ndarray) -> None:
    """Save the enforcement policy theta(e) at mid throughput: dynamic vs myopic."""
    k = 1  # omega = 1.0
    share = 100.0 * EGRID / QBAR
    m = share <= 10.0  # relevant range: steady state ~3%, current ~7%
    fig, ax = plt.subplots(figsize=(6.2, 4.0))
    ax.plot(share[m], dyn[m, k], color=BLUE, linewidth=2.0, label="Dynamic optimum")
    ax.plot(
        share[m],
        myo[m, k],
        color=VERMILLION,
        linestyle="--",
        linewidth=2.0,
        label="Myopic rule",
    )
    ax.axhline(
        static_theta(), color=GRAY, linestyle=":", linewidth=1.2, label="Static optimum"
    )
    ax.axvline(7.1, color=GRAY, linewidth=0.8, alpha=0.5)
    ax.set_xlabel("Inherited diverted volume, e / Q (%)")
    ax.set_ylabel("Enforcement effort, theta")
    ax.set_title("State-contingent enforcement rises with inherited evasion (diesel)")
    ax.legend(frameon=False)
    ax.grid(visible=True, color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIGDIR / "dynamic-policy.png", dpi=150)
    fig.savefig(FIGDIR / "dynamic-policy.pdf")
    plt.close(fig)


def main() -> None:
    """Solve the dynamic program, compare with the myopic rule, save the figure."""
    FIGDIR.mkdir(parents=True, exist_ok=True)
    w_dyn, pol_dyn = solve_dynamic()
    pol_myo = myopic_policy()
    w_myo = evaluate_policy(pol_myo)
    pol_static = np.full((NE, OMEGA.size), static_theta())
    w_static = evaluate_policy(pol_static)

    e0 = 0.071 * QBAR  # start at the 2025 non-declared share
    i0 = int(np.argmin(np.abs(EGRID - e0)))
    k0 = 1  # omega = 1.0
    at_risk_pv = 304.0 / (1.0 - BETA)  # discounted net revenue at risk, M euro

    print("Dynamic extension: road diesel, 2025 calibration")
    print(f"  beta={BETA}, lambda={LAM}, omega in {list(OMEGA)}")
    print("  enforcement effort theta at (e0, omega=1):")
    print(f"    static rule (constant)       = {static_theta():.3f}")
    print(f"    myopic (beta=0)              = {pol_myo[i0, k0]:.3f}")
    print(f"    dynamic optimum              = {pol_dyn[i0, k0]:.3f}")
    print("  steady-state diverted share e/Q at omega=1:")
    print(
        f"    static rule                  = {100 * steady_evasion(pol_static, k0):.2f}%"
    )
    print(
        f"    myopic                       = {100 * steady_evasion(pol_myo, k0):.2f}%"
    )
    print(
        f"    dynamic                      = {100 * steady_evasion(pol_dyn, k0):.2f}%"
    )
    g_static = w_dyn[i0, k0] - w_static[i0, k0]
    g_myo = w_dyn[i0, k0] - w_myo[i0, k0]
    print("  discounted revenue gain of the dynamic policy (M euro):")
    print(
        f"    vs static rule               = {g_static:.1f}  ({100 * g_static / at_risk_pv:.1f}% of PV at risk)"
    )
    print(
        f"    vs myopic rule               = {g_myo:.1f}  ({100 * g_myo / at_risk_pv:.1f}% of PV at risk)"
    )

    figure_policy(pol_dyn, pol_myo)
    print(f"\nFigure written to {FIGDIR / 'dynamic-policy.pdf'}")


if __name__ == "__main__":
    main()
