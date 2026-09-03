# Adversarial Review: On quantifying and optimizing fuel tax revenue under tax evasion

**Verdict:** Credible with reservations

## Is it credible?

The internal logic is sound. I rebuilt the closed-form results and they hold: the
best response `e* = (Q/2θ) r`, the implied effort `θ0 = r/2σ`, the detection at
the optimum `p* = r/2`, the enforcement optimum `θ* = [Qr(2τ − ρr)/4C]^{1/3}`, and
the gross and net revenue at risk all reproduce the calibration table and the code
to the reported digits. The reallocation gain the abstract cites (+34 million euro)
comes back as +34.4 in the numerical study. The paper is also honest in the places
that matter: it flags its estimator as an interested-party figure, states that the
upper bound conflates reduced-rate volume with evasion, and admits the linear
detection form removes any interior Laffer peak. None of the arithmetic is broken.

The reservations are about what the numbers rest on and how far the framing reaches
past them. Three points carry weight.

First, the empirical spine is a single source with an interest in the answer. Every
data-sourced row of the calibration comes from the EPCOL (2026) study, produced by
the association of incumbent fuel companies, whose members are the operators the
study exonerates and whose competitors it identifies as the evaders. The paper says
this. It does not change that the entire quantitative contribution inherits one
interested party's construction, with no independent series behind it. The one
external empirical citation, Balios et al. (2026), is online-first and is not used
for any number.

Second, the calibration's central input is a figure the paper argues against
elsewhere. The non-declared shares (7.1 percent for diesel, 5.8 percent for petrol)
are read off the EPCOL "average," the midpoint of an upper bound the paper's own
Section 4.3 says mixes professional-diesel refunds, marked gasoil, and timing with
evasion, and a lower bound (4 percent) the paper calls a market perception with no
source. The paper says the netted figure would be lower, then calibrates on the
un-netted one. The headline 461/304 million euro therefore sit on an input the text
treats as an upper bound.

Third, the two flagship framing claims outrun what is shown. The paper is cast as a
bilevel program reduced to an MPEC, but in the calibration every segment is interior,
so the complementarity machinery never binds and the problem separates into the
closed-form conditions the appendix now derives. The MPEC is presentation, not the
method that produces the numbers. And the policy headline, that the lever is
enforcement rather than a rate cut, follows from revenue rising across the range,
which is a property of the linear detection form (no interior peak) plus rates
assumed below a peak the paper never locates. The claim may be right; it is not
established.

The model is a clean, correct decision framework, and its structural results are
genuine. The step it does not earn is the leap from "internally consistent given
EPCOL" to "this is the revenue at risk and this is the policy." Read as a method
paper with an illustrative calibration, it is credible. Read as a measurement of
Portuguese fuel-tax evasion or a policy recommendation, it is not yet there. The
title promises the second reading; the evidence supports the first.

## The bottom line

The model and its derivations are correct and reproduce the reported figures. The
quantification is one interested party's estimate, calibrated on an input the paper
itself flags as upper-biased, so the euro totals are illustrative rather than
established. The MPEC framing and the "enforcement not a rate cut" conclusion claim
more than the interior calibration and the linear detection form deliver. The
central methodological contribution stands; the empirical and policy claims need
hedging.

## Verified findings

### Critical (threatens the central contribution)

1. **Section 5, Table 3 (calibration); Section 4.3** — The calibration target, the
   non-declared shares, is the EPCOL un-netted average. The same paper argues in
   Section 4.3 that the upper bound conflates legal reduced-rate volume and timing
   with evasion, and that the lower bound is an unsourced perception. Because gross
   at risk is `τ · e*` and `e*` is fixed by this share, every reported euro figure
   inherits an input the text describes as an upper bound. The honest netting
   exercise in Section 4.3 (2025 falling from about 460 to about 260 million euro)
   is never carried into the calibration. This is the load-bearing weakness: the
   quantitative contribution rests on a number the paper does not defend as a point
   estimate.

### Major (threatens secondary claims)

2. **Sections 3.3-3.4 (MPEC) and 5** — The bilevel-to-MPEC reformulation is not
   exercised. In the calibration all segments are interior, so the complementarity
   conditions do not bind and the solution is the closed-form best response plus the
   first-order conditions the appendix derives. The joint `(τ, θ)` optimum is
   characterized, not jointly solved: `τ` is pushed to a bound because revenue rises
   in range, and `θ` is set by its own condition. The MPEC is a correct framing but
   adds no computational content here; presenting it as machinery oversells what the
   results use.

3. **Section 5, first paragraph** — "The gross figure reproduces the EPCOL total of
   about 459 million euro" is offered as a calibration check. It is not independent:
   gross at risk is `τ · e*`, and both `τ` and `e*` are taken from EPCOL, so the
   figure reproduces EPCOL by construction. The check confirms arithmetic, not the
   model.

4. **Abstract, Introduction, Section 5** — The conclusion that "the lever for
   revenue is enforcement, not a rate cut" rests on net revenue rising across the
   plausible range of `τ`. That rise follows from the linear detection technology,
   which the paper acknowledges yields no interior Laffer peak, together with rates
   assumed below the peak. The peak location is never identified. A headline policy
   claim rests on a functional-form choice the paper lists only as a limitation.

5. **Section 3.1, Proposition 10 setting (separability); calibration** — Segments
   are treated as independent, and the model calibrates the non-declaration channel
   alone. The EPCOL study documents several motives, including reclassification to
   marked gasoil and professional diesel, that are cross-fuel substitution. Assuming
   separability removes exactly the channel the data flags, and the paper's netting
   discussion shows that channel is quantitatively large. The scope of the
   "framework applies to any differentiated excise" claim is narrower than stated.

6. **Section 6 (dynamic extension), equation (dyn-foc)** — The key comparative-static
   claim, that the bracketed shadow value of the diverted state is nonpositive and so
   the dynamic optimum exceeds the myopic rule, holds only where detection stays below
   `τ/(2ρ) ≈ 0.25`. Above that threshold the recovery `ρ = 2τ` makes a larger evasion
   stock a future seizure asset and the sign flips, which the numerical solution shows
   at slow adjustment. The section restricts to "adjustment fast enough that
   deterrence disciplines effort" but does not state the actual condition, so the
   proposition-level sign claim is established locally and asserted generally.

### Minor

7. **Section 3.4, Section 5** — "Net revenue at risk" subtracts the expected recovery
   `p ρ e`, which includes the fine (`F = k_F τ`). This books a deterrent penalty as
   fiscal revenue and nets it against the lost tax. The two are different objects; the
   choice should be stated, since with `ρ = 2τ` the fine is half the recovery term.

8. **Section 5, Table 3** — Potential throughput `Q` (6,231 and 1,925 ML) is sourced
   to "EPCOL" without the construction. It appears to be legal sales in litres plus
   evaded volume (5,790 + 442 ≈ 6,231 for diesel), which is coherent but should be
   shown, because `Q` is the denominator of the calibrated share.

9. **Appendix A.2, A.4** — Several quantitative anchors are asserted rather than
   pinned to a locatable figure: the OECD cost-of-collection ratio, the AT operating
   cost near 1.3 percent of revenue, ISP receipts of about 3.5 billion euro, and the
   US statutory penalty multiples attributed to Slemrod (2019). Give the table or page
   for each; the penalty multiples are in the Internal Revenue Code, not necessarily in
   Slemrod.

10. **Sections 5 and 6** — Two distinct optima both appear as "θ\*": the unconstrained
    enforcement optimum (about 5.2 for diesel, in the enforcement figure and the
    dynamic section) and the budget-constrained water-filling allocation (about 3.2 for
    diesel, in the allocation figure). A reader can conflate them. Label them.

11. **Throughout** — Uncertainty enters only through a one-way sensitivity band on the
    evasion share. The penalty, cost, discount, and adjustment parameters, and `Q`,
    move the results without a reported range. For a paper whose first verb is
    "quantifying," a joint uncertainty statement would help.

## Future research and revision

- **Calibrate on the netted estimate, or report both.** Carry the Section 4.3 netting
  into the calibration and make the netted figure (roughly 260 million euro for 2025)
  the central case, with the un-netted average as an upper bound. This aligns the
  headline with the paper's own best argument and removes the Critical finding.
- **Soften the two framing claims.** State that the MPEC reduces to closed forms under
  the interior calibration and is the general-case formulation, not the method used
  here. Reframe "enforcement not a rate cut" as conditional on rates lying below the
  revenue peak, and locate or bound that peak, or adopt a detection form that admits
  an interior peak so the claim can be tested.
- **Add the reclassification channel.** Since the data documents cross-fuel
  substitution, calibrate at least the marked-gasoil or professional-diesel channel
  as a second `g_i = Δ_i` segment, or state explicitly that separability is a
  modeling scope condition and the framework does not price the substitution the data
  shows.
- **State the dynamic condition.** Give the explicit `p < τ/(2ρ)` threshold under which
  the dynamic comparative static holds, and either bound the analysis to it or note
  that the over-recovery region is an artifact of `k_F = 1` to be handled separately.
- **Seek a second data source.** Even a partial independent series (customs seizures,
  the professional-diesel refund total from the tax authority, or a cross-country
  smuggling estimate) would move the empirical claim off a single interested-party
  report.
- **Propagate uncertainty.** Report the revenue at risk and the optimal effort over a
  joint range of the calibrated parameters, not a single share sweep.

## Method note

Attack pass surfaced 19 candidate findings; 11 survived verification (1 Critical,
5 Major, 5 Minor). Cut: 4 fabrications misattributed from the companion export-quota
paper's appendix (a storage/time-consistency result, an exporter-market-power
markdown, a linear-quadratic instrument comparison, and an inconsistent-agent claim
resting on them, none present in this manuscript); 2 killed by defense (the physical
per-litre penalty is exercised, since the seizure value `s = 0.777` exceeds `τ` and
dominates the sanction; and `Q` is not inflated once read as sales plus evaded
volume); and 1 killed as a standard Stackelberg commitment assumption
(evaders best-responding to a known enforcement level). The two closed-form
re-derivations and the numerical reproduction were confirmed against the code.
