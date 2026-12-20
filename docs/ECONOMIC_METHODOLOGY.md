# Economic methodology

> **This is a design. No forecasting model or backtest has been built.** Sections 3 to 12 describe what is planned. Section 13 lists **known problems in this design** that must be fixed first.

Literature marked **[S]** was confirmed only through search extracts or abstracts, on 20 December 2026. Literature marked **[K]** comes from background knowledge and must be checked against the paper before we implement from it. **[L]** marks our own live checks.

**Research question:** how accurately can statistical and machine learning models forecast macroeconomic indicators using only the information available at the time of prediction?

## 1. Principles

1. **Every forecast competes with a naive benchmark.** If it does not win, we say so.
2. **Only information available at the time.** No exceptions.
3. **No point forecast without an interval,** and no interval without its measured coverage.
4. **Statistical association is not causation.** Granger causality is called "predictive content" in our output.
5. **Negative results are published.** No acceptance test requires a model to win.
6. **Backtests and real forecasts are different evidence.** They are labelled and reported separately.
7. **Simple before complex.** A complex model must be compared with the simple ones under identical conditions.

## 2. Scope of v0.2

| Item | Choice | Reason |
|---|---|---|
| Economies | US and UK | Both have 335 monthly editions with none missing [L]. Credit: [OECD](../DATA_LICENSES.md) |
| Targets | Real GDP growth (quarterly), consumer price inflation (12-month), unemployment rate | Core macro variables with different revision behaviour |
| Horizons | GDP: 1, 2, 4 quarters. Inflation and unemployment: 1, 3, 6, 12 months | Standard policy horizons |
| Origins | Quarterly for GDP, monthly for the others | Matches publication |

The three targets behave differently, and the platform should show this:

- **GDP** is heavily revised. Average absolute revisions were 0.29 pp for the UK in 2005–2019, as large as average growth ([DATA_SOURCES.md](DATA_SOURCES.md)).
- **Unadjusted consumer prices** are rarely revised, so the main issue is publication delay.
- **Unemployment** is revised mostly through seasonal adjustment and population updates [K].

### Exact target definitions

| Target | US | UK |
|---|---|---|
| GDP | Real GDP, seasonally adjusted, quarterly growth | The same |
| Inflation | CPI, all urban consumers, all items, unadjusted | **CPI**, from OECD editions of March 2007 to May 2018, then ONS |
| Unemployment | Monthly rate, seasonally adjusted | Rate aged 16 and over, seasonally adjusted, **three-month average** |

Two UK points affect results:

- **Inflation.** OECD's UK series is RPI, then CPI, then CPIH, depending on the edition [L]. The gap between them averaged about one percentage point in the early editions, which is larger than most differences between models. We therefore use CPI throughout, from whichever source holds it on each date, with history from 1988. The evidence is in [DATA_SOURCES.md](DATA_SOURCES.md), section 2.
- **Unemployment.** Each month's figure is an average over three months, so neighbouring months share data. A one-month-ahead forecast is partly arithmetic. We report one-month UK results but do not compare them with US ones.

A forecast is scored only against an outcome with the same definition.

## 3. Models

### Benchmarks (built first)

| Model | Applies to | Economic reason | Known weakness |
|---|---|---|---|
| Random walk (no change) | Unemployment, inflation | Persistent series change slowly | Misses turning points |
| Atkeson–Ohanian: average inflation over the past year | Inflation | Phillips curve models did not improve on it for 1984–1999 [S] | Slow when inflation shifts, as in 2021–22 |
| Historical mean, rolling | GDP growth | Growth is close to unpredictable beyond short horizons [K] | Ignores the cycle |
| Autoregression, AR(p) | All | Captures momentum with few parameters | Poor with structural breaks |

### Candidates (v0.2)

| Model | Applies to | Economic reason | Known weakness |
|---|---|---|---|
| IMA(1,1), rolling window | Inflation | Separates lasting from temporary inflation. A simple version of the Stock–Watson trend-cycle model [S] | Adapts slowly to sudden change |
| Phillips curve regression | Inflation | Links inflation to labour market slack, the standard policy framework | Relationship is unstable; slack is measured badly in real time |
| Okun-type regression | Unemployment | Links unemployment to output growth | Varies over time and across labour markets |
| Small Bayesian VAR, Minnesota prior | All three jointly | Captures feedback between variables. Shrinkage avoids overfitting short samples | Reduced form: not a policy simulator |
| Equal-weight forecast average | All | Often hard to beat, with no weights to estimate [K] | Hides which model is informative |

That is four benchmarks and five candidates. We do not add models until these are evaluated.

### Later

| Model | Phase | Condition |
|---|---|---|
| Unobserved components with stochastic volatility | After v0.2 | If IMA(1,1) results justify it |
| Dynamic factor nowcast (Bańbura–Modugno [S]) | 7 | Needs a monthly panel with release dates. `statsmodels` provides `DynamicFactorMQ` [S] |
| Recession probability from the yield curve | Not planned | See below |
| DSGE | Out of scope | Specialist projects exist |

### Machine learning (phase 5)

These answer the second half of the research question. They start only after v0.2, when the baselines have published results to compare against.

| Model | Why it is included | Known weakness |
|---|---|---|
| Elastic net | Linear and readable. Tests whether more predictors help | Cannot capture non-linear effects |
| Random forest | Reported as the best of the methods compared in one study of US inflation with over 500 predictors [S] | Cannot forecast beyond the range it was trained on [K]. A later study found it did poorly in 2020–22 [S] |
| Gradient-boosted trees | Reported as more accurate than random forests on Canadian data [S] | Many settings, so easy to overfit |

Rules, fixed now:

- **Same protocol.** Same origins, vintages, truth and benchmarks as every other model.
- **Monthly targets first.** Inflation and unemployment offer hundreds of training months. GDP offers roughly 180 quarters by 2005 and only 60 main-sample forecasts, so GDP results are reported as exploratory.
- **Predictors** come from the same OECD edition for the same country, after each has passed the identity check. We will have about 20, not 500, so published results from larger datasets may not carry over.
- **Tuning** happens inside each origin, with time-ordered validation. No random cross-validation.
- **Three models, one declared tuning grid.** Neural networks are excluded until these are evaluated.
- **Intervals** come from past errors at the same horizon, as for the simple models.

**Why no recession probability yet.** The yield-curve model put the chance of a recession within a year at 66% in mid-2023 [S], and commentators have since called the 2022–24 inversion a false positive [S]. There are also few recessions to learn from. A single headline probability would mislead users.

## 4. Transformations

| Series | Transformation |
|---|---|
| Real GDP | Quarterly log growth × 100, seasonally adjusted |
| Prices | 12-month log change × 100, unadjusted |
| Unemployment | Level in models with a random walk prior, change otherwise |

- Unit-root tests (ADF and KPSS together) are reported as diagnostics. They do not choose the specification automatically, because they have low power in short samples.
- Growth rates are computed within one vintage only.
- Outliers are not removed by default. Any exclusion is declared before results are seen.

## 5. Forecast evidence and protocol

### Two kinds of evidence

| | Pseudo-real-time backtest | Prospective forecast |
|---|---|---|
| When made | After the outcome was known to the world | Before the outcome was released |
| Data used | The vintage available at each past date | The vintage available today |
| Look-ahead in data | Prevented by `as_of(t)` | Impossible |
| Hindsight in design | **Cannot be removed.** We know about 2008, 2020 and 2022 | Removed, for models fixed before publication |
| Sample size | Decades | Grows by one quarter or month at a time |

Backtests have two grades. **Vintage** means the data are as published at the time. **Assumed release date** means later data were cut back using a publication delay. The second is weaker and always says so. UK CPI before 31 March 2007 is in the second group.

### Rules for a prospective forecast

A forecast counts as prospective only if all of these hold:

1. The model, its settings and its code version were committed before the forecast was made.
2. The forecast, its intervals and its manifest were published in a public repository **before** the outcome's official release time.
3. The publication time comes from a third party, such as the hosting service's record of the push. Git's own dates can be set by the author and are not proof.
4. Published files are never edited. A correction is a new file that names the one it replaces, and both are scored.
5. Every scheduled forecast is scored, good or bad. A missed date is recorded as missed.

Until a target has at least 20 scored prospective forecasts, we show them individually and make no accuracy claims from them.

### Backtest steps

For each forecast origin `t`:

1. Build the information set with `as_of(t)`.
2. Transform, select lags and tune using that set only.
3. Fit the model.
4. Forecast every horizon, with a full predictive distribution.
5. Store the forecast with its data, code and configuration hashes.

**Window.** Expanding by default. A 15-year rolling window is the pre-declared sensitivity check.

**Horizon.** Counted from the last *observed* period, not the calendar date. A forecast made in February for the first quarter may be two steps ahead of the latest GDP figure.

**Evaluation periods.**

| Period | Use |
|---|---|
| 2005–2019 | Main sample |
| 2020 Q1–2021 Q4 | Reported separately, always |
| 2022 onward | Reported separately; small, and includes the inflation surge |

The 2005 start is feasible: the March 2005 editions hold GDP from 1960 for both countries [L]. Starting in 2000 would raise the GDP sample from 60 to 80 quarters and is also feasible, although US editions of February and March 2000 begin only in 1987 [L]. UK CPI begins in 1988, so an early start leaves it less history. The choice is committed **before** any accuracy result exists, in phase 2.

**Quarterly origins** are the March, June, September and December editions. From 2005, none of them is a short edition [L].

**What counts as the truth?** GDP has no single true value. We declare:

- **Primary:** the value in the edition three months after first publication. It reflects early source data but comes before most definitional changes.
- **Sensitivity:** the first estimate, and the latest edition.

If a ranking changes with the definition of truth, the scorecard says so. The outcome must have the same series definition as the forecast. If no such outcome exists, the forecast is listed as "not scored".

**The pandemic.** Dropping 2020 may be acceptable for estimating parameters but understates uncertainty when forecasting (Lenza and Primiceri [S]). v0.2 reports results with and without those observations in estimation. Volatility scaling follows if the Bayesian VAR needs it.

## 6. Evaluation

### Accuracy

| Measure | Purpose |
|---|---|
| RMSE relative to benchmark | Headline: below 1 means better than naive |
| Mean absolute error | Less sensitive to extreme quarters |
| Mean error | Bias |
| CRPS | Quality of the whole predictive distribution |
| Coverage of 50%, 80% and 95% intervals | Whether stated uncertainty is honest |
| Probability integral transform | Shape of calibration errors |

### Significance

| Situation | Test |
|---|---|
| Non-nested models | Diebold–Mariano with the Harvey–Leybourne–Newbold small-sample correction [K] |
| Nested models (AR inside a larger model) | Clark–West, because standard statistics are not normal when models are nested [S]. It tends to reject slightly too rarely [K] |
| Data subject to revision | Clark and McCracken (2009) show revisions can change the behaviour of these tests [S]. We state this limit beside every p-value |
| Multi-step forecasts | Autocorrelation-robust variance with lag at least horizon minus one |
| Many models at once | Holm correction, and the number of models tried is always shown |

### When may we say one model is better?

Only when **all** of these hold:

1. The comparison was written in the experiment file before the run.
2. The test is significant at 5% after correcting for the number of models and configurations tried.
3. The direction is the same under all three definitions of truth.
4. The result does not depend on 2020–21 alone.
5. The statement names the country, target, horizon, period and evidence label.

Otherwise the wording is "not distinguishable" or "lower average error in this sample, not statistically established". Neither means the models are equally good.

### How much can these tests detect?

We simulated a one-sided 5% Diebold–Mariano test with normal errors, one-step forecasts and an error correlation of 0.8 (4,000 draws):

| True improvement in RMSE | 60 forecasts | 100 forecasts | 200 forecasts |
|---|---|---|---|
| None | 5% | 5% | 5% |
| 5% | 16% | 21% | 33% |
| 10% | 36% | 53% | 79% |
| 20% | 86% | 98% | 100% |

The main GDP sample has 60 quarters. A model that is truly 10% better would be detected only about one time in three. With an error correlation of 0.9 it is 57%. This has three consequences:

1. **"Not significant" does not mean "no better".** The scorecard shows the confidence interval of the difference, not just a verdict.
2. **We cannot rank similar models.** The output groups them as "not distinguishable".
3. **Adding many models makes this worse,** which is why v0.2 is limited to nine and phase 5 to three more.

## 7. Uncertainty reporting

- Show 50%, 80% and 95% intervals. Never a bare number.
- Intervals reflect parameter and shock uncertainty. Simple models use past real-time errors at the same horizon.
- If the 80% interval historically contained the outcome 60% of the time, that figure appears next to the forecast.
- Coverage is itself uncertain. With 60 forecasts, a perfect 80% interval would still show anything from about 70% to 90%.
- Data uncertainty is shown separately: the latest GDP figure carries a typical-revision band.

## 8. Monetary policy analysis (phase 6)

**Purpose:** show what standard rules imply under stated assumptions. It does not say what a central bank should do.

| Rule | Formula |
|---|---|
| Taylor (1993) | `i = r* + π + 0.5(π − π*) + 0.5·gap` [S] |
| Balanced approach | `i = r* + π + 0.5(π − π*) + 1.0·gap` [S] |
| First difference | Change in the rate depends on the inflation deviation and the *change* in slack. Avoids needing `r*` or the gap level [K] |

**Real-time inputs.** Orphanides found that rule recommendations from real-time data differ considerably from those using revised data [S]. Policy calculations therefore use vintages, like forecasts.

**The output gap.** Orphanides and van Norden found that its revisions are about as large as the gap itself, mostly because trends are unreliable at the end of the sample [S]. We therefore:

- show at least three gap measures, such as the unemployment gap, the Hamilton filter and an official estimate
- do not use the HP filter as the main measure, given Hamilton's critique [S], while noting that Hamilton's own filter is also disputed [S]
- report the **range** of rule outcomes, never one line.

**The neutral rate.** `r*` is estimated, not observed. A New York Fed post on a related investor-based measure gives 95% bands of ±1.7 percentage points [S]. A one-point change in `r*` moves both level rules by one point, so uncertainty about `r*` alone can exceed the difference between rules.

**UK caution.** These rules were designed for the US. For the UK they are descriptive benchmarks only.

**Text analysis** of central bank statements is deferred. Sentiment scores are easy to produce and hard to validate.

## 9. International comparison (phase 7)

Series may be compared only if they share a `comparable_group`. Otherwise the platform refuses, or labels the difference.

| Issue | Rule |
|---|---|
| CPI, CPIH, RPI and HICP cover different baskets | Never ranked or spliced together without a warning |
| Annualised and quarterly growth | Converted to one convention and labelled |
| Levels across countries | Purchasing power parity for living standards, market rates for size |
| Seasonal adjustment differs | Compare 12-month changes, or adjusted with adjusted |
| Changing country groups | Fixed composition, always named |

## 10. Guarding against misleading conclusions

| Risk | Safeguard |
|---|---|
| Look-ahead bias | Information sets, plus planted-value tests |
| Hidden definition changes | Identity check of each series against its national source |
| Backtests mistaken for forecasts | Evidence label on every table and chart |
| Choosing a model after seeing results | Experiment file committed before the run; changes appear in history |
| Hidden trials | Every run is logged and counted in the report |
| Spurious regression | No level regressions on trending data without a cointegration argument |
| Over-reading small differences | "Not distinguishable" grouping |
| Unstable relationships | Results by sub-period, always |
| Causal wording | Banned words checked in report templates: "causes", "drives", "impact of" |
| Cherry-picked truth | Three truth definitions, with the primary one fixed here |

## 11. Language models

Language models **do not produce forecasts** in MacroTelos and never take part in historical backtests. The machine learning models in section 3 are different: they learn only from the data we give them at each origin.

Work by Lopez-Lira, Tang and Zhu argues that forecasting skill cannot be identified for periods inside a model's training data, because it may simply recall the outcome [S]. Sarkar and Vafa document the same leakage [S]. A language model "backtest" for 2022 tells us nothing.

If language model forecasts are ever studied, only forecasts archived **before** the outcome was published would count.

## 12. Experiment specification

Each experiment is a committed file. Its hash appears in every output.

```yaml
id: gdp-gbr-v1
evidence: pseudo_real_time_vintage
target: {area: GBR, concept: gdp_real, transform: qoq_log}
horizons: [1, 2, 4]
origins: {start: 2005-03-31, end: 2019-12-31, step: quarter}
window: expanding
truth: {primary: plus_3_months, sensitivity: [first, latest]}
benchmark: rolling_mean
models: [rolling_mean, ar_bic, bvar_minnesota, equal_weight]
metrics: [rmse, mae, bias, crps, coverage]
seed: 20261220
```

## 13. Known problems in this design

A review of this document on 20 December 2026 found the problems below. They are not yet corrected in the sections above. No result has been produced with the faulty design, because nothing has been built on it.

| # | Problem | Why it matters | Intended fix |
|---|---|---|---|
| 1 | The 2005–2019 sample is defined by when a forecast is **made**, not by the period it is about (sections 5 and 12) | It lets in outcomes from the pandemic. UK GDP fell 19.9% in the second quarter of 2020, so a few forecasts would dominate the average error | Assign each forecast to a period by the date it is about |
| 2 | Intervals rely on past real-time errors (section 7) | Almost none exist at the first forecast dates | Estimate errors inside each vintage |
| 3 | Two of the benchmarks are the **same model** for 12-month inflation (section 3) | Twelve monthly changes add up to the 12-month change, so "no change" equals "average over the past year" | Replace one |
| 4 | The autoregression and the IMA(1,1) are applied to 12-month rates of unadjusted prices (sections 3 and 4) | Overlapping months and seasonal patterns break their assumptions | Model monthly changes, then add them up |
| 5 | Models that combine quarterly GDP with monthly series have no stated frequency (section 3) | The joint model could not produce the one-month forecasts listed for it | State target, frequency and horizon for each model |
| 6 | Some editions repeat the previous month's latest figure | The same outcome would be counted twice. US unemployment has about 130 distinct targets in 2005–2019, not 180 | One forecast for each target period and horizon |
| 7 | The significance tests leave out the variance method and which tests belong together (section 6) | After correcting for eight tests, a true 10% improvement over 60 forecasts would be found only about 10% of the time | Small groups of tests, declared in advance |
| 8 | Tests on 2020–21 are not ruled out (section 6) | For forecasts 12 months ahead, the variance estimate failed in 22% of simulated samples | No significance tests on 2020–21 |
| 9 | Clark–West is listed beside Diebold–Mariano as if both showed greater accuracy (section 6) | Clark–West asks whether extra variables carry information. It can be significant when errors are larger | Use it only for "predictive content" |
| 10 | There is no rule for a month that was never collected | US 12-month inflation is undefined for October 2025 and October 2026 | State the rule, and never score those months |
| 11 | Short-horizon inflation forecasts look skilful because most of the 12 months are already known | Even if monthly inflation were unpredictable, using the known months would cut error by 26% at one month | Compare with a benchmark that uses the same months |
| 12 | The experiment file in section 12 leaves out settings that change results | A setting could be changed later and still look as if it had been declared | Require every setting, and reject incomplete files |

GDP intervals will probably be too narrow even after these fixes, because they would not include later revisions of the data.

Statements marked **[K]** have not been checked against a source. Those that define a test or a model must be checked before they are used.

## 14. References

- Atkeson and Ohanian (2001), discussed in [Stock and Watson (2008)](https://www.nber.org/papers/w14322.pdf)
- Stock and Watson (2007), [Why Has U.S. Inflation Become Harder to Forecast?](https://www.nber.org/papers/w12324)
- Faust and Wright (2013), [Forecasting Inflation](https://ideas.repec.org/h/eee/ecofch/2-2.html). Survey forecasts beat models, often by a wide margin [S], so surveys are a priority benchmark once their terms are confirmed
- Clark and McCracken (2009), [Tests of Equal Predictive Ability with Real-Time Data](https://ideas.repec.org/r/fip/fedlwp/2008-029.html)
- Clark and West (2007), described in [this later study](https://www.cambridge.org/core/services/aop-cambridge-core/content/view/0B4D706CDA6D4A2C883C3BDF397DCB18/S0266466623000154a.pdf/novel_approach_to_predictive_accuracy_testing_in_nested_environments.pdf)
- Lenza and Primiceri (2022), [How to Estimate a VAR after March 2020](https://www.nber.org/papers/w27771)
- Medeiros, Vasconcelos, Veiga and Zilberman (2021), [Forecasting Inflation in a Data-Rich Environment](https://ideas.repec.org/a/taf/jnlbes/v39y2021i1p98-119.html). The Canadian and 2020–22 findings come from a summary of Naghi et al. (2024) and must be read in the original before phase 5
- Bańbura and Modugno (2014), [factor models with missing data](https://ideas.repec.org/a/wly/japmet/v29y2014i1p133-160.html)
- Orphanides, [Monetary Policy Rules Based on Real-Time Data](https://www.federalreserve.gov/econres/feds/monetary-policy-rules-based-on-real-time-data.htm)
- Orphanides and van Norden, [The Reliability of Output Gap Estimates in Real Time](https://www.federalreserve.gov/econres/feds/the-reliability-of-output-gap-estimates-in-real-time.htm)
- Hamilton (2018), [Why You Should Never Use the Hodrick-Prescott Filter](https://www.nber.org/papers/w23429); critique by [Moura (2022)](https://www.bcl.lu/en/publications/Working-papers/162/BCLWP162.pdf)
- Philadelphia Fed, [using rules for benchmarking](https://www.philadelphiafed.org/-/media/FRBP/Assets/Economy/Reports/Monetary-Policy-Reports/mpr-251222-using-rules-for-benchmarking.pdf)
- New York Fed, [investor uncertainty about r*](https://libertystreeteconomics.newyorkfed.org/2026/08/a-window-into-bond-investors-uncertainty-about-r-star/)
- Yield curve: [St. Louis Fed (2023)](https://www.stlouisfed.org/on-the-economy/2023/sep/what-probability-recession-message-yield-spreads), [BMO](https://economics.bmo.com/publications/detail/9f5fe6ee-3de5-42b5-bf27-f67d7f591ebe/)
- Lopez-Lira, Tang and Zhu, [The Memorization Problem](https://arxiv.org/abs/2504.14765v2)
- Sarkar and Vafa, [Lookahead Bias in Pretrained Language Models](https://icml.cc/virtual/2025/48685)
