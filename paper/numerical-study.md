# Numerical study: Portuguese fuel taxation, 2025

This section calibrates the bilevel model in `model.tex` to Portuguese
white-fuel data for 2025 and computes the evasion response, the revenue at
risk, the optimal enforcement effort, and the budget-constrained enforcement
allocation. The code is `numerical_study.py`; the figures are in `figures/`.

The calibration is illustrative. Point values depend on assumed penalty and
cost parameters and on an evasion share taken from an industry study. The
qualitative structure is the result. Where a number is load-bearing, the text
says what it rests on.

## 1. Calibration

Two segments, road diesel and petrol, on the non-declaration channel, where the
per-litre saving is the full tax evaded, ISP plus the reverse-charge VAT. The
2025 values come from EPCOL (2026): the ISP and VAT shares of the retail price,
the sales volumes, and the non-declared volume. Diesel carries the larger
non-declared share because cross-border smuggling targets heavy-goods vehicles.

| Parameter | Road diesel | Petrol | Source |
|---|---|---|---|
| Potential throughput $Q$ (ML/yr) | 6,231 | 1,925 | EPCOL sales plus non-declared |
| Full tax $\tau$ (euro/L) | 0.802 | 0.955 | ISP + VAT, 2025 |
| Seizure value $s$ = cost price (euro/L) | 0.777 | 0.752 | pre-tax cost, 2025 |
| Fine multiple faced by evader $k_\varphi$ | 1.0 | 1.0 | assumed |
| Cash fine multiple recovered $k_F$ | 1.0 | 1.0 | assumed |
| Non-declared share (current) | 7.1% | 5.8% | EPCOL average |

Detection is $p(e,\theta)=\theta\,e/Q$, which gives the closed-form best
response $e^\ast=(Q/2\theta)\,g/(g+\varphi)$ from `model.tex`. The current share
implies the current enforcement effort $\theta_0$. The enforcement cost is
$\kappa(\theta)=\tfrac12 C\theta^2$ with $C=3.95$, set so the implied current
total enforcement spend is near 30 M euro.

## 2. Results

| Segment | $\theta_0$ | $e^\ast$ (ML) | Net revenue (M euro) | Gross at risk | Net at risk |
|---|---|---|---|---|---|
| Road diesel | 2.37 | 442 | 4,751 | 355 | 235 |
| Petrol | 3.09 | 112 | 1,751 | 107 | 68 |
| Total | | 554 | 6,502 | 461 | 304 |

Revenue at risk in 2025 is 461 M euro gross, the tax on the evaded volume, and
304 M euro net of the expected recovery on detected evasion. The gross figure
reproduces the EPCOL 2025 total of about 459 M euro, which is the calibration
check, since $\tau$ and the evaded volume are taken from that study. The net
figure is the model's own object and is one third smaller, because enforcement
recovers part of the loss.

### Revenue at risk widens with the tax

Figure `figures/revenue-gap.png` plots full-compliance revenue $\tau Q$ against
net revenue under evasion for diesel. The gap is the revenue at risk, and it
widens with the rate. Under this calibration net revenue rises across the whole
plausible range of $\tau$, so the interior Laffer peak of Proposition 3 lies
beyond it. The policy reading is direct: at Portugal's rates the fuel tax sits
on the rising part of the evasion-adjusted revenue curve, so the lever for
revenue is enforcement, not a rate cut.

![Revenue at risk](figures/revenue-gap.png)

### Evasion rises with the tax

Figure `figures/evasion-response.png` shows the non-declared share rising with
the rate for both fuels, the comparative static of Proposition 2. The dots mark
the current calibration, 7.1% for diesel and 5.8% for petrol.

![Evasion response](figures/evasion-response.png)

### Enforcement is below its optimum

Figure `figures/enforcement.png` plots the marginal value of enforcement against
its marginal cost for diesel. The two cross at $\theta^\ast\approx 5.2$, well
above the current effort of 2.37. At the current level the marginal value of
enforcement is about 100 M euro per unit of effort against a marginal cost near
9, so enforcement pays for itself far beyond where it now sits. This is
Proposition 4 read against the data.

![Enforcement optimum](figures/enforcement.png)

### The same budget, better allocated

Figure `figures/allocation.png` compares the current enforcement effort with the
water-filling optimum of Proposition 5 at a fixed 30 M euro budget. The optimum
moves effort from petrol to diesel, the larger base with more revenue at risk,
and raises revenue by 34 M euro without spending more. Current effort is higher
on petrol than on diesel; the optimal split reverses that.

![Budget allocation](figures/allocation.png)

## 3. Sensitivity and caveats

- The evasion share drives the revenue at risk one-for-one. At the EPCOL bounds,
  4% and about 10%, the gross figure runs from near 260 to near 660 M euro,
  against 461 at the 7% average.
- The penalty parameters $k_\varphi$, $k_F$ and the cost $C$ are assumed. They
  move the levels and the optimal effort, not the direction of the results.
- The calibration uses the EPCOL average, which is an interested-party figure.
  The netting of legal reduced-rate volume from the gap, the correction in
  `epcol-study-2026.md`, is not performed here; doing it would lower the evasion
  estimate and the revenue at risk.
- Detection is linear in the diverted volume, so no interior Laffer peak arises
  in range. A convex detection technology would bring the peak into the
  plausible band; the numerical finding is that Portugal's calibration does not.

## 4. What the study contributes

The study turns the model into numbers a customs authority can act on: a revenue
at risk that separates gross exposure from what enforcement recovers, a marginal
value of enforcement that shows the current effort is too low, and a reallocation
of a fixed budget that adds revenue at no extra cost. These are the outputs an
EJOR reader expects from the optimization, grounded in Portuguese data.
