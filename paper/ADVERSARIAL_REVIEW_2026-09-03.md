# Adversarial Review: On quantifying and optimizing fuel tax revenue under tax evasion

Target: `manuscript.tex` (v10), with the replication code `numerical_study.py`,
`dynamic_study.py`, and `estimation.py`. Math phase and code phase both applied.
This is a re-review after the revision that added the netting reframe, the channel
taxonomy (Table 2), the dynamic extension (Section 4.1) with its Appendix A.7
proof, ten added references, the causal diagram (Figure 2), and the five-section
structure.

**Verdict:** Credible with reservations.

## Is it credible?

Yes, as a modeling and optimization contribution. The core is sound and I could
reproduce it. The follower problem is strictly concave, the best response is the
closed form in Appendix A.1, and the comparative statics carry the signs the paper
states. I re-derived the two envelope conditions by hand: the rate condition
(eq. 11) and the enforcement condition (eq. 13) match term for term, and the
interior enforcement optimum simplifies to the cube-root formula in Appendix A.6,
which returns theta* = 5.2 for diesel at the calibration. The water-filling rule
and its greedy solution are standard and correctly stated. Running the code
returns exactly the numbers in the tables: gross revenue at risk 461 million euro,
net 304, a reallocation gain of 34 million at a fixed budget. The dynamic solver
returns 6.10 against a myopic 5.81 and a static 5.21, and the lambda = 1 case
collapses to the static optimum and becomes state-independent, as Proposition 7
claims. The Appendix A.7 contraction proof is correct: the operator maps
continuous functions to continuous functions by the maximum theorem, satisfies
Blackwell monotonicity and discounting, and the Banach argument then gives
existence, uniqueness, and geometric convergence.

The reservations are real but the paper meets most of them in the open. The
calibration is circular by construction, since the tax and the evaded volume are
taken from EPCOL, so the gross figure of about 460 million euro reproduces the
EPCOL total rather than testing the model against independent data. The paper now
states this in Section 4 in plain words. The single data source is an industry
association study, and every quantitative claim inherits that provenance; the
paper flags it as illustrative and reports the reduced-rate-netted central case
next to the gross upper bound. Honesty about a limitation does not remove it, but
it moves the paper from overclaiming to a scoped illustration, which is the right
posture for a method paper.

Three findings survive verification and are not yet met. First, the revenue-in-
rate result and the headline "the lever for revenue is enforcement, not a rate
cut" hold potential throughput fixed as the rate moves, so the only Laffer channel
in the model is evasion erosion. The paper attributes the absence of an interior
peak to the linear detection form, when the more basic reason is that legal
consumption does not respond to the rate. The direction likely survives at the low
short-run price elasticity of fuel demand, but the paper rests the claim on the
wrong mechanism and should ground it on an elasticity.

Second, the dynamic first-order condition (eq. 19) differentiates the value
function in the state, while Appendix A.7 proves only that the value function is
continuous. The standard route to differentiability fails here because the
per-period payoff is convex in the state through the recovery term, so the value
function is not obviously concave. The numerical results do not depend on this,
since value iteration with a grid search needs no derivative, so the quantitative
section stands and only the analytical first-order condition is heuristic.

Third, the dynamic section says it restricts attention to the region where
detection stays below tau/(2 rho) = 0.25 and that the calibrated path satisfies
it. At the paper's own 2025 state the dynamic policy puts within-period detection
at about 0.30, so the within-period marginal value of the diverted stock is
positive there, and the region is entered at and above the calibrated starting
point. The front-loading conclusion holds for a different reason, the negative
continuation value, but the stated justification does not cover the calibration in
the figure.

None of the three overturns a theorem or a reproduced number. They are gaps
between what the text claims and what the model delivers, in the section added
since the last review. The mathematics of the static model is clean and the
dynamic result is right in its numbers. On that basis the paper is credible, with
the reservations that the empirical layer is inherited and disclosed and that the
dynamic section needs the three repairs above.

## The bottom line

The paper establishes a well-posed bilevel model of joint rate and enforcement
choice under a physical per-litre penalty, with closed-form structure and a
budget-allocation rule, and a dynamic extension whose value function exists and is
unique. It does not establish its evasion magnitudes against independent data, and
it says so. The central methodological claim stands; the central policy readings
need the demand channel and two dynamic-section repairs before they carry the
weight the abstract puts on them.

## Verified findings

### Critical (threatens the central contribution)

None. The reproduced results and the two proofs I checked survive.

### Major (threatens secondary claims)

1. **Omitted demand response of the legal base.** Section 1 (lines 144-149),
   Section 4 (lines 707-713), Section 5 (lines 889-891). Revenue is
   R = tau (Q - e*) + p rho e* - kappa with Q fixed as tau varies, so the
   dominant term Q - e* falls only through evasion, not through demand. The paper
   credits the linear detection form for the absence of an interior peak, but a
   demand-inelastic legal base is the more basic cause: the classic Laffer peak
   comes from the taxed quantity shrinking with the rate, a channel the model
   switches off. Why it matters: the policy claim "enforcement, not a rate cut" is
   one of two the paper foregrounds. It probably survives at a short-run fuel price
   elasticity near -0.1 to -0.3, since the mechanical loss from a rate cut
   outweighs the demand gain, but the paper should state and cite that elasticity
   rather than lean on detection linearity.

2. **A first-order condition that uses derivatives the proof does not deliver.**
   Section 4.1.2, eq. 19 (lines 819-826) against Appendix A.7. The condition
   contains the state derivative of the value function. Appendix A.7 establishes
   continuity, existence, and uniqueness, not differentiability. The recovery term
   rho theta e^2 / Q makes the per-period payoff convex in the state, so the
   concavity route to a differentiable value function is not available. Why it
   matters: the analytical claim that the dynamic optimum exceeds the myopic rule
   rests on signing this condition. The numbers do not, since the solver uses value
   iteration and grid search, so the fix is to present eq. 19 as an interpretation
   and let the numerics carry the result, or to add a differentiability argument.

3. **The stated detection region excludes the calibration point.** Section 4.1.2
   (lines 828-837) against the numerical illustration (lines 843-851). The text
   restricts attention to detection below tau/(2 rho) = 0.25 and says the
   calibrated path satisfies it. At the 2025 state (e/Q = 7.1%) the dynamic policy
   sets theta = 6.09, this period's diverted share is 4.93%, and detection is
   0.300, so the within-period marginal value of the stock is +0.16, positive.
   The region is respected only from about e/Q = 5.7% downward, and the long-run
   steady state (e/Q = 3.25%, detection 0.17) sits inside it. Why it matters: the
   claim is contradicted by the paper's own headline dynamic state. The
   front-loading conclusion holds through the negative continuation term, so the
   repair is to restate the justification, not to withdraw the result.

### Minor

1. **Two meanings of "upper bound" and mixed netting baselines.** Section 3.3
   (lines 608-615). EPCOL's statistical upper bound is 795 ML; the paper also calls
   the EPCOL average (about 553 ML, about 460 million euro) an upper bound on
   evasion because it does not net reduced-rate volume. The volume sentence nets
   the 795 ML figure, then the revenue sentence nets from 460 to 260, which
   corresponds to the 553 ML average scaled to the 311 ML floor. Each number is
   right; the paragraph moves between the 795 and 553 baselines without saying so.

2. **Equilibrium detection is invariant to enforcement.** Appendix A.3
   (eq. A.5), Proposition 5. With p = theta e / Q and e* = Q r / (2 theta) the
   catch rate at the best response is p* = r/2, independent of theta. Enforcement
   acts only by shrinking the diverted volume, not by raising the catch rate, so
   the "detection" half of Proposition 5's "deterrence plus detection" reading is
   empty along the best-response locus. One sentence would set the reader straight.

3. **Risk-neutral evader under a risk-averse citation.** Section 2.2, eq. 1. The
   lower-level objective maximizes expected saving, so the follower is risk
   neutral, while the Allingham-Sandmo (1972) foundation the paper cites is
   risk-averse expected utility. The choice fits a firm better than a household, but
   the departure from the cited base goes unstated.

4. **The contraction proof compactifies the control without a word on it.**
   Appendix A.7 against eq. 18. The main-text Bellman maximizes over theta >= 0;
   the proof restricts theta to a compact interval with a positive floor. The
   restriction is without loss, since the payoff goes to minus infinity as theta
   goes to zero or to infinity, but the proof should say so.

## Future research and revision

- Add a demand block. Let potential throughput respond to the net-of-tax price
  with a stated elasticity, re-run the revenue curve, and report whether the peak
  stays out of range. If it does, the "enforcement, not a rate cut" reading gains
  a foundation; if it does not, the reading needs the qualification. Either way the
  claim then rests on the right channel.

- Repair the dynamic section. Present eq. 19 as an interpretive condition and state
  that the value function's differentiability is not established, or supply it.
  Restate the detection-region sentence so it matches the calibrated path: the
  steady state lies inside the region, the transient from the 2025 state does not,
  and the front-loading result comes from the continuation term rather than from
  the within-period sign.

- Separate the two "upper bounds." Use one label for EPCOL's statistical upper
  bound (795 ML) and another for the evasion upper bound implied by not netting
  (the average), and net a single baseline through the paragraph.

- Report the central-case magnitudes. The reallocation gain and the diesel
  under-enforcement gap are computed on the gross calibration, which the paper now
  calls an upper bound. Give the same two numbers on the netted central case, where
  diesel current effort is near 4.2 and petrol near 5.5, so the reader sees the
  policy magnitude for the case the paper prefers, not only for the one it
  downgrades.

- Add one line on the invariant catch rate, since p* = r/2 is a non-obvious
  implication a referee will notice.

## Method note

Attack pass surfaced about 18 candidate concerns; 7 survived verification (3
major, 4 minor). Cut about 11: several were derivations that checked out on an
independent re-derivation (the rate and enforcement envelope conditions, the
cube-root enforcement optimum, the water-filling weights, the closed-form best
response, the lambda = 1 reduction, and the reallocation code, which has no bug);
four were limitations the paper already states (calibration circularity, the
gap-identification circularity, top-down bounds rather than a point, and the
interested-party source); and the Laffer proposition's out-of-range peak is
disclosed. Findings were scoped strictly to `manuscript.tex` (Propositions br, cs,
laffer, mve, alloc, greedy, dp); no content from the separate export-quota paper
was attributed here. The ten added references were checked for placement and use,
not opened at source; Balios (2026) is online-first and should be confirmed before
submission.
