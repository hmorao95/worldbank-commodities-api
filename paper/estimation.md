# Section 4 draft: estimating the gap from real series

Section-draft companion to `manuscript.tex` (Section 4). The code is
`estimation.py`; the figure is `figures/estimation.{png,pdf}`.

## The estimator

The consumption gap is

```
G_i = Q*_i - D_i = e*_i + eta_i,
```

where `Q*` is potential taxable throughput, `D` is taxed releases (introductions
for consumption, IC), `e*` is the diverted volume, and `eta` collects legal
reduced-rate volume and timing. This is the bridge from Section 3.7 of the model.

## Real series and sources

- IC of white fuels: ENSE, monthly, tonnes to litres with DGEG densities
  (diesel 0.840, petrol 0.746 kg/L).
- Excise revenue: Banco de Portugal, series bpstat 88878, net of refunds.
- Sales: DGEG.

These reach us through the annexes of EPCOL (2026). A direct pull and an
independent build of `Q*` from demand fundamentals (fleet, distance, income) are
future work, gated by network access in this environment.

## Reconstruction

The estimator gives an upper bound (IC minus the volume implied by excise
revenue), a lower bound (four percent of sales, a market perception), and their
average.

| Year | Lower | Average | Upper (ML) | ISP+VAT at risk (M euro) |
|---|---|---|---|---|
| 2023 | 304.9 | 381.0 | 457.2 | 279.6 |
| 2024 | 308.1 | 482.8 | 657.5 | 382.5 |
| 2025 | 311.0 | 552.9 | 794.7 | 459.8 |

Total excise-plus-VAT at risk over the period, on the average estimate, is
1,122 million euro.

## Netting the reduced-rate volume

The upper bound is not evasion. It equals evasion plus the volume whose excise
revenue falls short of the standard rate, chiefly the professional-diesel refund
that returns part of the ISP to licensed hauliers after the fuel has entered IC
at the full rate, plus timing between IC and collection. Netting subtracts that
volume.

For 2025 (upper bound 794.7 ML):

| Reduced-rate netted (ML) | Corrected upper (ML) | Share of upper netted |
|---|---|---|
| 0 | 794.7 | 0% |
| 100 | 694.7 | 13% |
| 200 | 594.7 | 25% |
| 300 | 494.7 | 38% |
| 484 | 311.0 | 61% |

Netting toward the perception floor of 311 ML scales the 2025 revenue at risk
from about 460 to about 260 million euro. Identifying the reduced-rate volume
needs the professional-diesel refund series from the tax authority. Until then
the average is the working estimate for calibration and the bounds frame the
uncertainty.

## Caveats

The reconstructed bounds come from an interested-party study and are not netted.
A top-down consumption gap identifies bounds, not a point, without
transaction-level data. The netting parameter is a sensitivity here, not a
measured value; the AT refund series would fix it.
