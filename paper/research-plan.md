# Fuel Tax Evasion under a Differentiated Excise: A Customs-Authority View

Research plan and model derivation. Setting: Portugal, the excise on petroleum
and energy products (ISP) and the Autoridade Tributária e Aduaneira (AT).
Empirical approach: a consumption-based tax gap. Language: English.

This document fixes the argument, derives the theory, and specifies the
empirical design before any prose drafting begins. It is the blueprint the
paper draft will follow.

---

## 1. The one-sentence claim

A legal low-rate variant of a heavily taxed good creates an arbitrage that
generates evasion, and a tax authority that observes only an aggregate
consumption signal must infer the hidden diversion and set enforcement against
it.

Fuels in Portugal are the setting. The mechanism travels to any tiered excise:
marked gasoil against road diesel, reduced tobacco tiers, reduced-rate VAT
goods. The paper is about the enforcement cost of tax differentiation, read
through the eyes of the authority that has to price it.

## 2. Why this is more than one country's tax gap

The failure mode for a paper of this kind is a well-measured number that stays
inside its setting: "Portugal loses X euros to fuel fraud." That number is
useful to the AT and to no one else. Three moves lift the ceiling.

**Portable mechanism.** The object of study is not fuel fraud. It is the
arbitrage that a differentiated rate schedule opens. The marked-gasoil relief
exists to lower costs for agriculture, fishing, and heating. That same relief
is the cheapest evasion technology in the system: reclassify road diesel as
marked gasoil and pocket the difference. The paper isolates the enforcement
cost of the carve-out itself. Any excise with a tagged low-rate variant faces
the same trade-off.

**Contact with a canonical object.** Optimal commodity taxation (Ramsey,
extended to evasion by Cremer and Gahvari 1993, and to administration by
Slemrod and Yitzhaki 2002) sets rates as if collection were free. Once
enforcement is endogenous, the second-best rate on road diesel and the true
social cost of the marked-gasoil relief both move. The paper recomputes them.
The evasion elasticity with respect to the rate differential is the elasticity
that enters that calculation, the fuel analogue of the Fisman and Wei (2004)
evasion gap.

**The authority as signal extractor.** A top-down tax gap is usually treated as
an accounting residual. Here it is an equilibrium object. The authority does not
see diversion; it sees a gap between potential and taxed consumption, and that
gap equals evasion plus measurement noise. The paper models how the authority
reads the signal and how the gap responds to the rate and to enforcement. That
reframing is the paper's methodological contribution.

## 3. Institutional background (Portugal)

The paper needs a compact institutional section. The load-bearing facts:

- **ISP** (Imposto sobre os Produtos Petrolíferos e Energéticos) is a per-litre
  excise. Road petrol and road diesel carry high rates; marked gasoil (gasóleo
  colorido e marcado) carries a low rate and is restricted to agriculture,
  fishing, and heating. A CO2 add-on (adicionamento) indexed to the EU
  allowance price applies since 2015.
- **Marked gasoil** is dyed and chemically marked. Using it in a road vehicle,
  or laundering the marker and reselling it as road diesel, is the primary
  reclassification fraud. Eligibility and control tightened over the 2010s
  through the electronic control system for marked gasoil.
- **Duty suspension** moves fuel between warehouses under the EU Excise Movement
  and Control System (EMCS). Diverting a suspended consignment onto the market
  without releasing it for consumption is the non-declaration fraud.
- The **AT** enforces through roadside marker tests, warehouse audits, EMCS
  reconciliation, and seizures. Penalties combine recovered tax, per-litre
  fines, and seizure of the goods and vehicles.

These facts pin down the two evasion margins the model formalizes:
reclassification (pay the low rate) and non-declaration (pay nothing).

## 4. Theoretical model

### 4.1 Environment

A competitive fuel distribution sector releases a volume $Q$ (litres) of a road
fuel for consumption. The statutory road rate is $t_H$ per litre. A legal
low-rate variant exists at rate $t_L < t_H$. Write the rate differential as
$\Delta = t_H - t_L > 0$.

A representative distributor diverts a volume $e \in [0, Q]$ out of the
high-rate base. Diversion takes one of two forms:

- **Reclassification.** Declare $e$ as the low-rate variant. Per-litre tax
  saving $g = \Delta$.
- **Non-declaration.** Release $e$ without declaring it. Per-litre tax saving
  $g = t_H$ plus the evaded VAT, since the reverse-charge VAT on the
  intra-community acquisition is never self-assessed. This is the fuel analogue
  of missing-trader VAT fraud and, on the 2023-2025 evidence, the dominant
  channel in Portugal.

The analysis treats one margin at a time with a single saving parameter $g$;
the margins add up across the two.

### 4.2 Enforcement and penalties

The authority detects diversion with probability

$$p = p(e, \theta), \qquad p_e > 0, \quad p_\theta > 0, \quad p_{ee} \ge 0,
\quad p \in [0,1].$$

Detection rises with the diverted volume $e$: a larger diversion leaves a larger
trace in marker tests, in EMCS reconciliation, and in the aggregate consumption
gap the authority watches. Detection rises with enforcement effort $\theta$,
which scales inspection intensity and technology. Convexity in $e$ delivers an
interior optimum.

Fuel penalties attach to the physical good, not to the evaded tax alone. If
caught, the distributor pays the evaded tax $g \cdot e$ plus a per-litre
sanction $\varphi \cdot e$, where $\varphi > 0$ collects the value of seized
goods and statutory per-litre fines. This volume-based penalty is the natural
customs case and, as Section 4.4 shows, it is what makes evasion respond to the
rate. The income-tax literature usually assumes a fine proportional to the
evaded tax, under which the rate response can vanish (the Yitzhaki 1974
neutrality). Fuel enforcement seizes litres, so the model departs from that
assumption on institutional grounds.

### 4.3 The distributor's problem

The distributor chooses $e$ to maximize the expected saving from diversion
relative to full compliance:

$$G(e) = \underbrace{g\,e}_{\text{tax saved}} - \underbrace{p(e,\theta)\,(g +
\varphi)\,e}_{\text{expected sanction}} = e\big[g - p(e,\theta)(g+\varphi)\big].$$

The first-order condition for an interior optimum is

$$\boxed{\,p(e^*,\theta) + e^*\,p_e(e^*,\theta) = \dfrac{g}{g+\varphi}\,.}$$

The left side is the marginal detection cost of one more diverted litre: the
litre itself is detected with probability $p$, and it raises detection on all
inframarginal litres through $e\,p_e$. The right side is the marginal reward per
unit of expected sanction. The distributor diverts until the two equate.

### 4.4 Results

**Proposition 1 (extensive margin).** Diversion is positive, $e^* > 0$, if and
only if
$$p(0,\theta) < \frac{g}{g+\varphi}.$$
Evasion starts only when the tax saving is large relative to the expected
sanction at zero diversion. Higher $g$, lower $\varphi$, and lower $\theta$ push
the sector across this threshold.

**Proposition 2 (comparative statics).** Where $e^* > 0$,
$$\frac{\partial e^*}{\partial g} > 0, \qquad
\frac{\partial e^*}{\partial \varphi} < 0, \qquad
\frac{\partial e^*}{\partial \theta} < 0.$$

*Proof sketch.* Write the first-order condition as $H(e,\theta) \equiv p + e
p_e - g/(g+\varphi) = 0$. Then $H_e = 2p_e + e p_{ee} > 0$. Differentiating,
$H_g = -\varphi/(g+\varphi)^2 < 0$, $H_\varphi = g/(g+\varphi)^2 > 0$, and
$H_\theta = p_\theta + e p_{e\theta} > 0$ under $p_{e\theta} \ge 0$. The implicit
function theorem gives the three signs.

The economic content is in $\partial e^*/\partial g > 0$. Evasion rises with the
tax saving, which is the rate differential $\Delta$ on the reclassification
margin and the level $t_H$ on the non-declaration margin. This is the
Allingham-Sandmo (1972) and Fisman-Wei (2004) prediction on the consumption
margin. The positive sign survives here because the sanction $\varphi$ is
per-litre. If the penalty were purely proportional to the evaded tax and
seizures were absent, the intensive margin would not respond to $g$. The model
nests that neutrality and shows what breaks it: the physical, volume-based
enforcement that customs authorities actually use.

**Risk aversion.** A concave objective lowers the level of $e^*$ and, on the
non-declaration margin, can weaken the rate response through the Yitzhaki
channel. The reclassification margin holds up better because the low-rate variant
fixes the reference and the arbitrage is $\Delta$, a difference the distributor
faces directly. The empirical work leans on the differential for this reason.

### 4.5 The authority's problem

The AT chooses enforcement $\theta$ to maximize expected net revenue from the
fuel:

$$R(\theta) = t_H\,Q - g\,e^*(\theta) + p\big(e^*(\theta),\theta\big)\,
\big(g + F\big)\,e^*(\theta) - c(\theta),$$

where $F$ is the monetary fine recovered per detected litre, $c(\theta)$ is the
enforcement cost with $c' > 0$, $c'' > 0$, and $e^*(\theta)$ is the
distributor's best response (the authority moves first). The optimal effort
$\theta^*$ solves $R'(\theta) = 0$. Enforcement works through two channels: it
deters ($e^*$ falls) and it detects (higher $p$ on the diversion that remains).
The marginal value of enforcement, $\mathrm{MVE} = c'(\theta^*)$, is estimable
and answers the operational question: does another euro on marker tests or EMCS
audits pay for itself. It is the enforcement elasticity of revenue of Keen and
Slemrod (2017), specialized to a differentiated fuel excise.

### 4.6 The bridge to the observable gap

The authority never sees $e^*$. It sees a consumption gap,
$$\mathrm{Gap}_t = Q^*_t - D_t,$$
where $Q^*_t$ is potential taxable consumption built from fundamentals and $D_t$
is the declared, taxed volume. Diversion lowers the declared volume,
$D_t = Q_t - e^*_t$, while potential consumption carries measurement error and
legal leakage, $Q^*_t = Q_t + \eta_t$. Hence
$$\boxed{\,\mathrm{Gap}_t = e^*_t + \eta_t\,.}$$

Two implications organize the empirics. First, the gap is evasion plus noise,
so a top-down tax gap confounds the two and the paper must bound $\eta$. Second,
because $e^*_t$ responds to $g_t$ and $\theta_t$ through Proposition 2, the gap
inherits those responses:
$$\mathrm{Gap}_t = \alpha + \beta\,g_t + \gamma\,\theta_t + \eta_t, \qquad
\beta > 0, \quad \gamma < 0.$$
The coefficient $\beta$ is the paper's central estimand. It is the evasion
semi-elasticity with respect to the tax saving and the input to both the
optimal-enforcement condition and the second-best rate calculation.

## 5. Empirical strategy

### 5.1 Constructing the consumption tax gap

**Potential taxable consumption $Q^*$.** Two routes, used together as a check on
each other:

1. A bottom-up build-up from the vehicle fleet by fuel type, average annual
   distance, fuel economy, and, for the marked-gasoil counterfactual,
   agricultural activity and heating-degree-days.
2. A structural fuel-demand estimate using price and income elasticities,
   anchored to a base period judged to have low evasion.

**Declared volume $D$.** Monthly releases for consumption from DGEG and ISP
receipts from the AT and DGO.

**Gap and revenue gap.** $\mathrm{Gap} = Q^* - D$; the revenue gap weights the
volume gap by $\Delta$ on the reclassification margin and by $t_H$ plus VAT on
the non-declaration margin.

**Improving on the EPCOL (2026) gap.** The industry study estimates non-declared
volume as IC minus the volume implied by ISP revenue. That difference cannot
capture smuggled fuel, which never enters IC, and instead measures reduced-rate
volume (marked gasoil, refunded professional diesel) plus timing, a bias the
study concedes. The paper compares apparent consumption $Q^*$ against taxed
releases $D$ (IC), and nets out the legal reduced-rate volume before attributing
any residual to evasion. See `epcol-study-2026.md`.

### 5.2 Identifying the effect of the rate on evasion

The estimand $\beta$ needs variation in the tax saving that is plausibly
unrelated to the noise $\eta$. Four sources:

- **Rate reforms over time.** The 2023 fold-in of the road-service contribution
  into the ISP rate, a large discrete change; the annual CO2 add-on, whose
  formula is mechanical and tied to the EU allowance price; and the 2022-2024
  crisis discounts.
- **The road-diesel to marked-gasoil differential** and reforms to
  marked-gasoil eligibility and control. A difference-in-differences around a
  tightening of eligibility compares diesel, exposed to the differential,
  against petrol, which has no low-rate variant.
- **Cross-fuel panel.** Petrol, road diesel, marked gasoil, and LPG differ in
  rates and in whether a low-rate variant exists. Two-way fixed effects absorb
  common shocks.
- **Border variation.** The Portugal-Spain rate differential drives legal
  cross-border refuelling. Distance to the border and the Spanish rate separate
  legal cross-border purchases, a component of $\eta$, from illegal diversion.

### 5.3 Estimating equation

$$\mathrm{Gap}_{ft} = \alpha_f + \lambda_t + \beta\,g_{ft} + \gamma\,
\mathrm{Enf}_{ft} + X_{ft}\,\delta + \varepsilon_{ft},$$

with $f$ indexing fuel or product and $t$ time. $\alpha_f$ are fuel fixed
effects, $\lambda_t$ time effects, $g_{ft}$ the per-litre tax saving,
$\mathrm{Enf}_{ft}$ enforcement intensity (marker tests per unit volume, EMCS
audits, seizures, control-system coverage), and $X_{ft}$ controls (the Spanish
differential, border exposure, heating-degree-days, GDP, fleet). The model
predicts $\beta > 0$ and $\gamma < 0$.

### 5.4 From reduced form to policy

A calibration step recovers the parameters of the detection function
$p(e,\theta)$ from the estimated responses and the enforcement data. With those
in hand the paper computes:

- the optimal enforcement effort $\theta^*$ and the marginal value of
  enforcement $\mathrm{MVE}$ for each instrument;
- the induced-evasion cost of the marked-gasoil carve-out, the revenue lost to
  the reclassification arbitrage the relief opens;
- the second-best ISP structure that trades revenue, the distributional goal of
  cheap agricultural and heating fuel, and the enforcement cost of the
  differential.

### 5.5 Threats and remedies

- **The gap confounds evasion with noise $\eta$.** Triangulate the top-down gap
  with bottom-up seizure and inspection counts. Bound $\eta$ with sensitivity
  analysis. Net out legal cross-border refuelling with the Spanish differential
  and border distance. Control for fleet turnover and efficiency trends. A
  Portuguese natural experiment puts diesel cross-border leakage near the
  Spanish border at 6 to 9 percent of sales after a rate increase (Environmental
  and Resource Economics, 2024), which anchors that correction.
- **Enforcement responds to the gap (simultaneity).** Use lagged enforcement and
  instrument it with staffing and budget shocks and with the rollout dates of
  EU-mandated control systems. Those rollouts shift $\theta$ for reasons
  unrelated to the contemporaneous evasion shock.
- **Rates respond to revenue needs (rate endogeneity).** Lean on pre-announced
  schedule changes and the mechanical CO2 add-on formula.
- **Stockpiling around rate changes.** Control with leads and drop transition
  months.

## 6. Data

Public sources, Portugal and the EU:

| Source | Series |
|---|---|
| DGEG | Monthly fuel releases for consumption; retail prices |
| AT / Portal das Finanças | ISP receipts; marked-gasoil volumes; inspections; seizures |
| DGO | Budget execution; ISP revenue |
| ENSE | Introductions for consumption (IC); reserves and biofuel-title data |
| Banco de Portugal | ISP revenue series (bpstat 88878) |
| INE | GDP; industrial production; CPI; vehicle indicators |
| IMT / ACAP | Vehicle fleet and registrations by fuel |
| Eurostat / DG TAXUD | Excise duty tables; energy balances; cross-country rates |
| IPMA | Heating-degree-days |
| World Bank Pink Sheet | Crude and refined-product world prices |

The World Bank Pink Sheet series enter through the `worldbank-commodities`
package in this repository. They provide cost shifters and let the paper model
pre-tax price pass-through. That pass-through separates price-driven demand
movements from diversion in the gap.

## 7. Contribution and expected results

- A quantified evasion elasticity with respect to the ISP differential, the
  fuel analogue of the Fisman-Wei missing-imports elasticity on the consumption
  margin.
- A revenue-at-risk estimate and its time path.
- The marginal value of each enforcement instrument, an operational number for
  the AT.
- The true social cost of the marked-gasoil relief once induced evasion is
  priced, and a second-best ISP recommendation.
- An independent estimate positioned against EPCOL (2026), the incumbent
  industry study, which reports 1,121 M€ of ISP plus VAT lost over 2023-2025 but
  rests on an interested-party method that conflates exemptions with evasion.

## 8. Limitations to state plainly

- A top-down gap identifies bounds, not a point, without transaction-level
  microdata. The paper triangulates rather than claiming a single true number.
- The consumption approach forgoes the transaction-level identification that
  customs microdata would allow. Reforms and cross-fuel variation compensate,
  and the choice is stated as a constraint, not a strength.

## 9. Paper structure and length targets

Target a 30-to-40-page applied paper.

1. Introduction and contribution. 3 pages. Lead with the arbitrage mechanism and
   the transmissible sentence.
2. Institutional background. 2 pages.
3. Model. 5 to 6 pages. Sections 4.1 to 4.6.
4. Data and the consumption gap. 3 pages.
5. Identification. 3 pages.
6. Results and the evasion elasticity. 5 pages.
7. Policy: enforcement value and the second-best rate. 4 pages.
8. Conclusion. 1 page.
Appendix: proofs, data construction, robustness.

## 10. Next steps

1. Confirm the empirical scope: sample period, fuels, and monthly against annual
   frequency.
2. Assemble the DGEG, AT, and INE series and build the first consumption gap.
3. Formalize the proofs of Propositions 1 and 2 in an appendix.
4. Draft the introduction around the transmissible sentence once the first gap
   series exists.

## Key references

See `literature-and-data.md` for the full sourced review, positioning, and the
Portuguese institutional evidence. Core anchors:

- Allingham, M. G., and A. Sandmo. 1972. "Income Tax Evasion: A Theoretical
  Analysis." *Journal of Public Economics* 1 (3-4): 323-338.
- Balios, D., et al. 2026. "Fuel Sector Tax Evasion and Smuggling in the
  European Union." *International Journal of the Economics of Business* (online
  first).
- Keen, M., and J. Slemrod. 2017. "Optimal Tax Administration." *Journal of
  Public Economics* 152: 133-142.
- Cremer, H., and F. Gahvari. 1993. "Tax Evasion and Optimal Commodity
  Taxation." *Journal of Public Economics* 50 (2): 261-275.
- Fisman, R., and S.-J. Wei. 2004. "Tax Rates and Tax Evasion: Evidence from
  'Missing Imports' in China." *Journal of Political Economy* 112 (2): 471-496.
- Kleven, H. J., M. B. Knudsen, C. T. Kreiner, S. Pedersen, and E. Saez. 2011.
  "Unwilling or Unable to Cheat? Evidence from a Tax Audit Experiment in
  Denmark." *Econometrica* 79 (3): 651-692.
- Marion, J., and E. Muehlegger. 2008. "Measuring Illegal Activity and the
  Effects of Regulatory Innovation: Tax Evasion and the Dyeing of Untaxed
  Diesel." *Journal of Political Economy* 116 (4): 633-666.
- Slemrod, J., and S. Yitzhaki. 2002. "Tax Avoidance, Evasion, and
  Administration." In *Handbook of Public Economics*, vol. 3, 1423-1470.
- Yitzhaki, S. 1974. "A Note on Income Tax Evasion: A Theoretical Analysis."
  *Journal of Public Economics* 3 (2): 201-202.
