# Scientific decision records, 18 December 2026

These records settle five questions left open by the sprint. Each gives the evidence, the decision and how to reverse it.
None changes `INCONCLUSIVE`, `CALIBRATION_NOT_ACCEPTED`, `SCIENTIFICALLY_VALIDATED = 0` or the provisional status of the
RSI.

| Record | Question | Decision |
|---|---|---|
| SDR-010 | Which RSI value is reported? | 0.5995581764290283. The value 0.5959143907173985 is withdrawn. |
| SDR-011 | Is the ±0.010 °C/yr margin justified? | No source supports it. It is kept, labelled exploratory. |
| SDR-012 | Should the semiannual cycle be in the primary trend model? | Yes, for the reported trend. Its significance is not established. |
| SDR-013 | Case C | The failure stays documented as a limitation of attribution. |
| SDR-014 | Paper | Attribution claims stay withdrawn; trend sensitivity is reported in full. |
| SDR-015 | May `model_b` become the default? | No. Its labels failed the planned check, and so did those of `model_a`. |

---

## SDR-010. Reported RSI value

**Question.** Two values were in circulation: 0.5995581764290283 and 0.5959143907173985. Which is reproducible and traceable
to the implementation?

**Evidence.**

1. `docs/RSI_SPECIFICATION.md` (v1.1.0, Option A) defines the RSI over exactly four alternatives, REP_1 to REP_4, with four
   expected. `analysis/rsi.py` implements that definition.
2. `docs/evidence/sensitivity_results.json` records the four scores: weekly 0.2, monthly 0.2, 0.5° grid
   0.9986302550693418 and 1° grid 0.9996024506467712. Coverage is 4 of 4 and there is no reversal, so the RSI is their mean,
   **0.5995581764290283**.
3. A fresh run of `scripts/run_phase7_3_multidimensional_evaluation.py` with the current code gives the same four scores and
   the same mean to the last digit.
4. The first public release (commit `3f73ead`, 5 December 2026) reported "Authoritative Numerical RSI (SDR-008): 0.599558".
5. 0.5959143907173985 first appears on 7 December 2026 in commit `083c997`, already labelled canonical, with no derivation.
   No script, test, evidence file or database in the repository produces it. The three `data/backups/phase5b_*/invariants_*.json`
   files only list it as a search term, with 0 matches. With weekly and monthly fixed at 0.2, it would need the two grid
   differences to sum to 0.00041 °C/yr; the committed sum is 0.000044.

**Decision.** Report **0.5995581764290283** as the provisional RSI. Withdraw 0.5959143907173985 as a value with no
traceable origin. Do not edit evidence files to make either value agree with the other.

**What the value means.** For these four alternatives the RSI cannot exceed about 0.60 with five years of data, because
weekly and monthly averaging cannot be labelled stable (see `SYNTHETIC_VALIDATION_REPORT.md` §2.3). 0.5996 is therefore close
to the highest value the design allows. It is not evidence of moderate stability.

**Other values that are reproducible but are not the reported RSI.**

| Value | What it is |
|---|---|
| 0.5802624429625265 | Mean of eight scores in the seven-dimension evidence package. A different set of alternatives. |
| 0.7295884706299084 | The same eight scores with each dimension weighted equally. Diagnostic only. |
| 0.5995450086421372 | The four scores when every fit includes the semiannual cycle (SDR-012). |

**Scope of the change.** Current documents, the interface and its tests now show 0.5995581764290283. Dated reports written
before this record keep their text, which records what was claimed at the time.

**To reverse.** Show a committed computation that produces 0.5959143907173985 from committed inputs, then restore it in
`frontend/src/utils/scientificGovernance.ts` and the documents listed in the commit for this record.

---

## SDR-011. Equivalence margin (PROT = ±0.010 °C/yr)

**Question.** What justifies the margin? If nothing does, remove it or label it exploratory.

**Evidence.**

1. The original decision record (SDR-006, commit `cb12426`) and `docs/RSI_SPECIFICATION.md` declare the margin. Neither
   gives a source or derivation.
2. The GCOS requirement for sea surface temperature lists a stability of 0.1 K per decade at threshold level and
   0.01 K per decade at goal level ([GCOS ECV table](https://gcos.wmo.int/node/24896);
   [WMO OSCAR requirement 1023](https://space.oscar.wmo.int/requirements/view/1023), citing GCOS-245). The threshold equals
   0.010 °C/yr. GCOS defines threshold as "the minimum requirement to be met to ensure that data are useful". The pages read
   do not define stability itself. Their units, K per decade for a single dataset, point to the drift of a data record over
   time. Nothing in them concerns how far two analyses of the same data may differ in trend.
3. Equivalence-testing practice asks for a smallest effect size of interest justified before the data are seen (for example
   [Lakens, *Improving Your Statistical Inferences*, ch. 9](https://lakens.github.io/statistical_inferences/09-equivalencetest.html)).
   The project has not stated one.
4. Re-applying the labelling rule to the committed intervals (`scripts/sweep_equivalence_margin.py`,
   `docs/evidence/margin_sensitivity/results.json`) gives the same labels, 3 stable and 18 inconclusive, for every margin from
   0.001 to 0.020 °C/yr. Two more are stable at 0.030, six in all at 0.050, and 17 at 0.150. No margin produces an unstable
   label.

**Decision.** Keep 0.010 °C/yr in the code, so that stored experiments replay unchanged, and label it **exploratory**
wherever it is described. Say that it equals the GCOS threshold for the stability of a sea surface temperature record, and
that this requirement concerns data records, not agreement between analyses, so it was not the basis for the choice and does
not justify it. Report the sweep with every set of labels.

**Why not remove it.** TOST needs a margin, and the labels do not change across a factor of 20 below and above the current
value. Removing it would break replay of every stored experiment without changing a conclusion.

**Consequence for claims.** "Stable" means "within an exploratory tolerance of 0.010 °C/yr". The three stable results are
coarser grids whose differences are below 0.0004 °C/yr; they stay stable for any margin above that.

**To reverse.** State a smallest effect of interest with a source, then rerun the 22 comparisons with it.

---

## SDR-012. Semiannual cycle in the primary trend model

**Question.** Does the better fit justify adding the semiannual cycle to the primary model? Decide on the trend and its
uncertainty, not on fit.

**Process.** The plan and decision rule were committed before the script was written (commit `b9c91f0`,
`SEASONAL_MODEL_EVALUATION.md` Part 1). The trends of both models were already known and are disclosed there. Results are in
Part 2 of the same file.

**Evidence, against the four rules set in advance.**

| Rule | Result |
|---|---|
| R1 the cycle recurs every year | Amplitude 0.59 to 0.76 °C in each of the five years; first maximum within 7 days of the five-year date |
| R2 it predicts held-out years | Error falls from 0.43-0.66 to 0.21-0.39 °C in all five years |
| R3 leaving it out biases the trend | Annual-only bias +0.020 to +0.024 °C/yr, 18 to 35 Monte Carlo errors; with the cycle, bias within ±0.001 |
| R4 adding it costs little when absent | Error larger by 0.2% to 0.7% |

The trend difference between the models is fully accounted for by the omitted semiannual terms (0.02327 °C/yr both ways).
Over five years, each 1 °C of semiannual amplitude can shift the annual-only trend by up to 0.039 °C/yr. Over 20 years the
figure is 0.0024, so the problem is specific to short records.

**Decision.** The primary trend estimate is the annual and semiannual model (M2, `model_b`): **+0.0575 °C/yr**. The
annual-only estimate, +0.0807, is reported beside it as inflated by the omitted semiannual cycle (~0.023 °C/yr).

**What may not be claimed.** The narrower M2 intervals are not reliable. In simulation with the fitted cycle, nominal 95%
intervals covered the true trend in 37% to 85% of series, at every bandwidth from 8 to 180 days and residual memory from 15
to 60 days. Coverage reached 95% in only one setting: a cycle varying by year, 15-day memory and a 60- or 90-day bandwidth. The
simulated standard deviation of the trend was 0.030 to 0.055 °C/yr, so ±2 standard deviations includes zero. **The trend is
therefore statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags).** The p values of 0.005 to 0.025 must not be quoted as evidence of
warming.

**What does not change.**

- The 22 comparisons have the same labels under both models (`comparisons_model_b.json`): 3 stable, 18 inconclusive,
  1 unsupported.
- The RSI under M2 is 0.5995450086421372, a difference of 0.000013.
- The application's default model stays `model_a`, so stored experiments replay unchanged. A run can now request
  `model_b` through the API (`analysis_spec.model_specification`). Every fit in the run then uses it: maps, bootstrap,
  HAC errors and paired comparisons. Before this change, HAC and paired inference always used `model_a`.
- Making `model_b` the application default needs a further decision. Its intervals cover less well than those of
  `model_a`, which are accidentally widened by the cycle left in the residuals. The labels under `model_b` therefore need a
  calibration check first.

**Limits.** One region, one product, five years. Five years cannot separate a trend from year-to-year variability. The
simulation uses AR(1) noise, which does not reproduce the residual correlation of 0.34 at 90 days.

**To reverse.** Show that the cycle does not recur, or that M2 is more biased than M1 under a realistic simulation.

---

## SDR-013. Case C stays a documented failure

The combined change was detected in 20 of 20 seeds, but attribution assigned 100% to spatial resolution in every seed,
although the instability needed two changes together. Case C failed its pass rule, which was set in advance. The failure
stays in:

- `docs/validation/KNOWN_LIMITATIONS.md` (section 3, items 7 and 9),
- `docs/FINAL_SPRINT/SYNTHETIC_VALIDATION_REPORT.md` (Case C and Part 6),
- `docs/FINAL_SPRINT/PAPER_CORRECTIONS.md` (results 5.4 and limitation 8),
- the attribution text in `analysis/attribution.py`, which names the dimensions left out.

It is not to be removed or softened until a joint-effect test passes Case C under a rule set in advance.

---

## SDR-014. Paper corrections

1. The attribution claims stay withdrawn: no "cause", no percentage shares, no "identifies which dimension caused".
2. The paper reports the trend under both seasonal models, at every bandwidth tested, with the bootstrap and the simulation
   result. It states that the trend is statistically established at all tested HAC bandwidths (p = 0.025 at m = 90 lags).
3. The margin is described as exploratory, with the sweep.
4. The RSI is 0.5996, provisional, with its ceiling of about 0.60.

The text is in `PAPER_CORRECTIONS.md`.

---

## SDR-015. Application default after the label check

**Question.** SDR-012 kept `model_a` as the default until the labels under `model_b` had been checked. Do they pass?

**Evidence.** A check planned before it was run (`LABEL_CALIBRATION_MODEL_B.md`, commit `480a947`) applied the production
labelling to synthetic pairs with known differences, 100 seeds per cell. Grid coarsening was labelled correctly every time
under both models. Monthly averaging was inconclusive every time, even at twice the margin. For a smaller-region type of
alternative, a true difference inside the margin was labelled `UNSTABLE` in 13% to 18% of seeds under `model_b` and 14% to
15% under `model_a`, against a limit of 5%.

**Decision.** The default stays `model_a`. The reason is not that `model_a` labels better: both fail the same way. The
paired interval is too narrow when the alternative has its own correlated noise, and `UNSTABLE` tests against zero rather
than the margin.

**Consequence.** An `UNSTABLE` label for a subdomain comparison is not reliable evidence on its own. None of the 22 real
comparisons is `UNSTABLE`, so no committed label changes. Fixing this needs a method change, for example testing
`UNSTABLE` against the margin or widening the paired interval. That is a separate decision.

**To reverse.** Rerun the check after a method change; switch the default only if C1 to C3 pass.

---

## Verification of these changes

- Backend, full suite: all passed except two API tests that hit a 60-second polling deadline while three heavy jobs
  shared the machine. Both files pass in full when run alone.
- Genuine NOAA tests: 19 passed on an idle machine. One timed out under the same load earlier.
- Frontend: typecheck and lint pass; 201 of 201 unit tests pass.
- Browser, synthetic: 41 of 41 pass against a fresh build. An earlier run failed because the served bundle predated the
  interface changes. A run under heavy load lost its temporary mask file.
- Browser, real data: 9 of 9 pass.
- `scripts/evaluate_seasonal_model.py` and `scripts/sweep_equivalence_margin.py` reproduce their committed outputs byte
  for byte. The real database hash is unchanged.
