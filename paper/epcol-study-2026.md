# EPCOL (2026): extraction and critical appraisal

Source: EPCOL, "Irregularidades operacionais e regulatórias no Sistema
Petrolífero Nacional," April 2026. EPCOL is the Associação de Empresas
Portuguesas de Combustíveis e Lubrificantes, the former APETRO. Its associates
are the incumbent majors: Galp, BP, Repsol, Moeve and Prio.

Read this as an interested-party document, not a neutral estimate. The study
attributes the non-declared volume to smaller operators outside the EPCOL
membership, and its lower bound rests on the associates' own market perception.
The paper uses the study as a benchmark, a data map, and a foil, and re-derives
any headline number independently.

## 1. Headline estimates (2023-2025, "reference period")

Central case is the average of an upper and a lower bound (see Section 3).

| Dimension | 2023 | 2024 | 2025 | Total |
|---|---|---|---|---|
| Non-declared volume (ML) | 381.00 | 482.80 | 552.85 | 1,416.65 |
| ISP loss (M€) | 169.50 | 238.10 | 296.46 | 704.06 |
| VAT loss (M€) | 110.12 | 144.44 | 163.39 | 417.95 |
| Reserves shortfall (M€) | 0.78 | 3.85 | 2.64 | 7.27 |
| Biofuels shortfall (M€) | 7.09 | 7.09 | 7.09 | 21.27 |

Combined ISP plus VAT loss is near 1,121 M€ over three years. The average
non-declared volume rises 45.10 percent across the period. The 2025 average of
552.85 ML is about 71 percent above a 2021 market-perception estimate (181 to
371 ML, mean 276 ML). The study frames 553 ML as roughly 17,276 tanker trucks a
year at 32,000 litres each, near 24 percent of the trucks implied by total
white-fuel imports.

Cross-check on scale: total white-fuel sales run near 6.2 million tonnes a year,
close to 7,400 to 7,600 ML once converted to litres. The average estimate then
implies non-declared volume near 7 percent of consumption, and the upper bound
near 10 percent, both above the 4 percent market perception the study uses as
its floor.

`[flag]` The biofuels row (21.27 M€) is internally inconsistent with Section
4.2, which reports 103.15 M€ of ENSE penalties over the period (45 actions: 34
concluded at 81.87 M€, 11 pending at 21.27 M€). The 21.27 M€ in the summary
equals the pending amount, not an annual figure. Use 103.15 M€ with the
concluded/pending split, and flag the discrepancy.

## 2. The evasion channel the study identifies

The dominant channel is non-declared land import of white fuels across the
Portugal-Spain border, done by smaller operators. Border checks find vehicles
whose fuel volume does not match the electronic administrative document (e-DA),
or that lack the transport document. The fuel never goes through introduction
for consumption (IC), so neither ISP nor VAT is paid.

This is the non-declaration margin of the model (`g = t_H`, full ISP plus VAT
saved), not the marked-gasoil reclassification margin. The reference period is
dominated by the cross-border smuggling channel, so the paper leads with that
margin and treats marked gasoil as secondary.

The VAT mechanism matters. Intra-community acquisitions are exempt at origin and
the buyer self-assesses at destination (reverse charge, 23 percent). Non-declaration
at entry defeats both the ISP at IC and the self-assessed VAT. This is the
missing-trader structure, applied to fuel.

## 3. The study's methodology (a consumption gap)

The non-declared volume is bracketed by two bounds, computed monthly, then
averaged.

**Upper bound (Limite 1).** IC volume minus the volume implied by ISP revenue.
`Volume não declarado = IC − (ISP revenue / weighted-average ISP rate)`.
IC comes from ENSE; ISP revenue from Banco de Portugal (bpstat series 88878).
Revenue in euros is converted to litres by dividing by a sales-weighted average
ISP rate; tonnes convert to litres with DGEG densities (diesel 0.840, petrol
0.746 kg per litre).

**Lower bound (Limite 2).** Four percent of total monthly white-fuel sales, a
figure from EPCOL associates' market perception.

**Central case.** The monthly arithmetic mean of the two bounds.

Loss equations:
- `ISP loss = non-declared volume × average ISP`.
- `VAT loss = non-declared volume × (average cost price + average ISP) × 23%`.

Bound behavior: the upper bound rises from 457.15 to 794.72 ML (+73.84 percent);
the lower bound stays near 305 to 311 ML (+2.01 percent); the average rises from
381 to 552.85 ML.

The study lists its own limitations: fiscal benefits and reduced-rate regimes
(professional diesel, agriculture, fishing) mean part of IC pays less than the
standard ISP, so an average rate understates the taxed volume; the timing gap
between IC and ISP collection; the density conversion; and mixed data sources.

## 4. The critical problem with the upper bound

The upper bound does not measure what the study claims. Non-declared imports
never enter IC by construction, so they cannot appear in `IC − ISP-implied
volume`. What that difference captures instead is fuel that did enter IC but
paid less ISP per litre than the standard rate implies: reduced-rate and exempt
volume (marked gasoil, refunded professional diesel) plus timing mismatches.
The study's own limitation 1 concedes the exemption bias. So the upper bound is
close to a measure of legal reduced-rate volume, not smuggling, and it drives
most of the growth in the headline average.

The lower bound is an assumption: 4 percent of reported sales, sourced from the
associates. Smuggled fuel sold outside the reporting system sits in neither IC
nor reported DGEG sales, so a fixed fraction of reported sales does not identify
it either.

The correct consumption gap for smuggling compares apparent consumption (built
from independent fundamentals, or from a demand model) against taxed releases
(IC), and nets out the legal reduced-rate volume before attributing any residual
to evasion. That is the identification the paper supplies and the EPCOL study
does not.

Two further weaknesses: a persistent unit ambiguity in the document (axes
labelled euro per litre that carry tonnes or litres; tonnes and litres used
interchangeably), and the conflict of interest, since the recommended
operator-level scrutiny and public-tender exclusion would raise rivals' costs.

## 5. Data and institutional facts the study supplies

Useful and, where public, directly citable.

**ISP rates (euro per litre), reference period.** Petrol near 0.460 (2023),
0.45036 (2024), 0.49752 (2025). Diesel 0.296 to 0.324 (2023), 0.30354 (2024),
0.36160 (2025). The diesel-petrol differential averages near 0.13. The
Portaria list is in the study's Annex 1. `[verify]` these against the Portarias.

**PVP decomposition, period average.** Diesel PVP 1.583€ = 52.14 percent cost +
29.16 percent ISP + 18.70 percent VAT. Petrol PVP 1.714€ = 46.59 percent cost +
34.71 percent ISP + 18.70 percent VAT. The fiscal share of PVP rose over the
period (diesel 44.8 to 50.8 percent; petrol 50.8 to 56.0 percent) as the cost
component fell and ISP rose.

**Portugal-Spain gap, period average.** PVP higher in Portugal by 0.145 (petrol)
and 0.099 (diesel) euro per litre. The pre-tax cost is higher in Spain, so the
whole retail gap is tax. Tax share of PVP: petrol 47.56 (ES) vs 53.43 (PT);
diesel 42.99 (ES) vs 47.88 (PT). Spain VAT is 21 percent against 23 in Portugal.

**Market structure.** Liberalized, prices monitored by ERSE. Four operator groups
(ERSE): bandeira (Galp, Repsol, BP, Moeve, Prio), low-cost, hypermarket,
independent. Stations in mainland Portugal fall from about 3,249 (2023) to 3,118
(2025): Galp about 22 percent, Repsol about 15, BP about 14, independents about
22, hypermarkets about 10, Moeve about 8, Prio about 8. Refining is Galp only,
at Sines. EPCOL associates hold about 91 percent of white-fuel sales by volume;
other operators about 9 percent and rising.

**Imports.** White fuels about 90.55 percent from Europe. Diesel mainly from
Spain (about 69 percent of the period) and the Netherlands (about 13). Petrol
mainly Spain (about 68) and the Netherlands (about 26). Diesel import volumes
(tonnes): 1,522,774 (2023), 1,151,788 (2024), 1,387,481 (2025). Petrol: 343,482,
299,700, 484,124.

**Volumes.** IC and sales series are monthly in the annexes. Diesel averages
419,738 tonnes a month of IC, petrol 105,903. Diesel IC falls about 1 percent
across the period, petrol rises about 13; the mix shifts from 81/19 to 79/21.
Sales run near 6.2 million tonnes a year, roughly flat.

**Enforcement architecture.** EMCS for duty suspension; e-DA accompanies
transport; e-DIC formalizes IC and triggers ISP. Biofuel titles (TdB), with a
1,760€ compensation per missing title (Despacho 21/DGEG/2024). Reserves under
DL 165/2013 (90 days), charges per ton.coe of 2.50 (2023) and 3.14 (2024-2025);
non-compliance 7.27 M€, or 4.88 percent of the amount due.

**Data sources named.** ENSE (IC), Banco de Portugal bpstat series 88878 (ISP
revenue), DGEG (sales, imports and exports, densities). These are concrete
additions to the data map.

## 6. Implications for the paper

- Lead the model with the non-declaration cross-border margin and add the VAT
  dimension alongside ISP. The reverse-charge mechanism is the fuel analogue of
  missing-trader VAT fraud.
- Position the paper against EPCOL (2026) as the most recent Portuguese
  benchmark, and improve on it: a consumption gap that nets out legal reduced-rate
  volume and timing, rather than the IC-minus-ISP-revenue difference, which
  conflates exemptions with evasion.
- The customs-border optic is confirmed by the study's own account: the fraud is
  quantity subdeclaration on the e-DA and non-declaration at the Portugal-Spain
  land border.
- Add the named public data sources: Banco de Portugal bpstat (ISP revenue),
  DGEG imports and densities, ENSE IC series.
- Treat the 1,121 M€ figure as an interested-party upper estimate, and state the
  bias direction openly when citing it.
