# Economic methodology

> **No backtest has been scored, so there are no accuracy results.** What is built: forecast dates, the benchmark models, four standard statistical models, intervals, outcome definitions and stored forecasts. Everything else here is planned, and is marked as such.

| Part | State |
|---|---|
| Forecast dates, horizons and steps (section 2) | **Built** |
| Benchmark models and their intervals (sections 3 and 7) | **Built** |
| Four single-series statistical models, and how they are estimated (section 3) | **Built.** Tested on artificial data only |
| Units, start of history and months never collected (section 4) | **Built** |
| Outcome definitions, and a count of what can be scored (section 5) | **Built** |
| Stored forecasts (section 5) | **Built,** on the user's own computer. Not published, so never counted as made in advance |
| Models with several series (section 3) | Planned |
| Revised-data backtest (section 5) | Planned |
| Accuracy, significance tests and coverage reports (sections 6 and 7) | Planned |
| Experiment files (section 12) | Planned |
| Forecasts published in advance (section 5) | Planned, phase 3 |
| Machine learning, policy rules and country comparison | Later phases |

Literature marked **[P]** was checked on 21 December 2026 against the publisher's own record. What it is cited for was read in its abstract, contents page or description. Literature marked **[S]** was confirmed only through search extracts or abstracts, on 20 December 2026. Literature marked **[K]** comes from background knowledge and must be checked against the paper before we implement from it. **[L]** marks our own live checks.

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
| Forecast dates | End of each quarter for GDP, end of each month for the others | Matches publication |
| Horizons | GDP: 0, 1, 2 and 4 quarters. Others: 0, 1, 3, 6 and 12 months | Standard policy horizons, and a nowcast |
| **Main horizon** | One quarter, or three months | Chosen before any result. Tests are weakest at long horizons |

**A horizon counts from the forecast date,** not from the last published figure. Horizon 0 is the month or quarter just ending, whose figure is not out yet. It is called a **nowcast** and reported separately. A model must often look further ahead than the horizon, because publication is late:

| Forecast made on 31 March 2010 | Newest figure | Horizon 3 is about | Steps for the model |
|---|---|---|---|
| UK unemployment | November 2009 | June 2010 | 7 |
| US unemployment | January 2010 | June 2010 | 5 |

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
- **Unemployment.** Each month's figure is an average over three months, so neighbouring months share data. The newest figure is normally four months old [L], so even a nowcast then shares no month with it.

A forecast is scored only against an outcome with the same definition.

## 3. Models

### Benchmarks (built)

| Target | Main benchmark | Also run |
|---|---|---|
| GDP growth | **Rolling mean** of the last 40 quarters | Mean since 1960; no change |
| 12-month inflation | **Base effect:** published months as they are, and each coming month at its average for that calendar month over five years | No change |
| Unemployment rate | **No change** | |

The main benchmark was chosen by argument, before any accuracy was measured, so it cannot have been picked to flatter another model.

**Why the base effect matters.** Most of a 12-month rate a few months ahead has already happened. A model that uses the known months will beat "no change" by arithmetic alone. This benchmark uses the same months, so it takes that advantage away.

**Familiar benchmarks that are left out,** because they are these under another name or do not fit:

- A random walk with drift in the *level* of GDP is the historical mean of growth.
- Repeating last year's monthly price changes gives no change in the 12-month rate. So does using average inflation over the past year, the benchmark of Atkeson and Ohanian [S].
- A historical mean or a trend for unemployment. The rate is persistent and bounded, and does not return to a fixed average quickly [K].

### Single-series models (built)

| Model | Name in the program | Applies to | Economic reason | Known weakness |
|---|---|---|---|---|
| Autoregression, lags chosen by BIC | `ar_bic` | All | Captures momentum with few parameters | Poor with structural breaks |
| ARMA(1,1) | `arma_11` | GDP growth | Allows a shock to fade gradually | Two parameters that can cancel out |
| Seasonal ARIMA (0,1,1)(0,1,1)12, the "airline" model | `airline` | Prices | Separates lasting from temporary inflation, with seasonality | Adapts slowly to sudden change |
| Exponential smoothing with a damped trend | `damped_trend` | Unemployment | Follows a trend without extending it for ever | Late at turning points |

**They have not been scored on real data.** Nothing here says that any of them forecasts well, or better than a benchmark.

**Exact form.** All of it happens inside one edition. *g* is quarterly GDP growth and *p* the price index, both as 100 × log. *m* is the monthly change in *p*, *u* the unemployment rate and *ε* the shock.

| Model | Equation | Limits |
|---|---|---|
| Autoregression | *x*ₜ = *c* + φ₁*x*ₜ₋₁ + … + φₖ*x*ₜ₋ₖ + *ε*ₜ, where *x* is *g*, *m* or *u* | *k* from 0 to 4 for GDP, and 0 to 13 for monthly targets |
| ARMA(1,1) | *g*ₜ − μ = φ(*g*ₜ₋₁ − μ) + *ε*ₜ + θ*ε*ₜ₋₁ | \|φ\| ≤ 0.99, \|θ\| ≤ 1 |
| Airline | (1 − B)(1 − B¹²)*p*ₜ = (1 + θB)(1 + ΘB¹²)*ε*ₜ, where B means "one month earlier" | \|θ\| ≤ 1, \|Θ\| ≤ 1 |
| Damped trend | Level ℓₜ = α*u*ₜ + (1 − α)(ℓₜ₋₁ + ϕ*b*ₜ₋₁). Trend *b*ₜ = β(ℓₜ − ℓₜ₋₁) + (1 − β)ϕ*b*ₜ₋₁ | 0 ≤ β ≤ α ≤ 1, ϕ from 0.80 to 0.98 |

- **Autoregression** uses least squares. The number of lags is the one with the lowest BIC (Schwarz, 1978 [P]), compared over the same periods.
- **The other three** use maximum likelihood with normal shocks. The airline model is in Box, Jenkins, Reinsel and Ljung (2015), section 9.2 [P]. The damped trend follows Gardner and McKenzie (1985) [P], in the additive form of Hyndman and Athanasopoulos (2021), section 8.2 [P].
- **Prices.** The autoregression forecasts monthly changes, which are then added up over 12 months. The airline model forecasts the price level, and takes the 12-month change from that.
- **Every limit is fixed.** It was chosen before any result, is recorded with each forecast, and is never tuned.

**Estimated again at every date.** To find its past errors, a model must forecast from every earlier date in the edition. At each one it chooses its lags and estimates its parameters again, from the figures up to that date only. Nothing carries over from a later date, or from another edition. The program can also estimate every 3 or 12 periods. That option is tested on artificial data, but no stored real forecast uses it.

**A silent failure is worse than a loud one.** An optimiser can stop early, or on a lower hill, and give no warning. In our tests on artificial data the library did so often. So its answer is only a starting point:

1. Fit with `statsmodels`, for at most 500 steps.
2. Climb from there to the top of that hill.
3. Climb from **every** peak within 2 points of the best log-likelihood, on a grid that covers every allowed value. None is left out for lying close to the answer so far. From a peak on a limit, also climb along that limit, because a slight dip can hide the best answer from a free climb.
4. **Check.** All four must hold: every number is finite; nothing nearby is better by more than 1e-7; no grid point is better by more than 1e-7; and no such peak is left without a climb.
5. If the check fails, search once more with another method (Nelder–Mead, at most 2,000 steps), and check again.
6. If that fails too, the fit has **failed**, and is never used.

There is no randomness, so the same figures always give the same answer.

**A remaining limit: this search does not guarantee the best possible estimate.** The grid has gaps. A hill too narrow to show as a peak on it, and not reached by any climb, would be missed, and nothing would warn of it. **Such hills exist.** At 1 of about 37,000 artificial past dates, the best ARMA hill did not show on the grid. The program still found it, but only because it also starts from the library's answer. If both had missed it, a worse estimate would have been accepted. Comparing with a separate search on thousands of artificial series is the evidence that this is rare. It is not proof that it cannot happen. An earlier version of step 3 did miss a hill. [VALIDATION.md](VALIDATION.md), section 6, says how that was found and put right.

**What a failed fit does.**

| Where it fails | What happens |
|---|---|
| On the forecast date itself | **No forecast is made.** The reason is stored in its place |
| On an earlier date, needed only for the interval | The parameters from the latest fit that worked are used, with the figures up to that date. **The exact dates are stored with the forecast** |
| On an earlier date, before any fit has worked | That date gives no past error. It is listed too. If fewer than 40 errors are left, no forecast is made |

The second row is a compromise. Leaving those dates out could make an interval look better than the method deserves, because fits tend to fail when the figures are unusual. Using slightly older parameters is what a forecaster would have done that day. It means that some past errors come from parameters that were not re-estimated, so the stored forecast says how many and which. Tests plant failures at known dates and compare the stored lists with them exactly.

**Two labels are not failures.** They are stored with the forecast:

| Label | Meaning |
|---|---|
| At a limit | The best value lies on the edge of the allowed range. This is common for θ near ±1, when growth is close to pure noise |
| Weakly identified | The figures cannot tell nearby values apart. The parameter means little by itself, but the forecasts are nearly the same. This includes a damped trend with alpha at zero: the level and trend are never updated, so beta has no role |

### Models with several series (planned, each only if it can be justified)

| Model | Applies to | Economic reason | Known weakness |
|---|---|---|---|
| Autoregressive distributed lag | Unemployment on GDP growth, inflation on unemployment | Okun-type and Phillips curve relationships | Relationships are unstable |
| Small Bayesian VAR | All three jointly | Feedback between variables, with shrinkage for short samples | Reduced form: not a policy simulator |
| Equal-weight average of forecasts | All | Often hard to beat, with no weights to estimate [K] | Hides which model is informative |

The list is short on purpose. Every extra model makes a real difference harder to establish.

### Later

| Model | Phase | Condition |
|---|---|---|
| Unobserved components with stochastic volatility | After v0.2 | If the seasonal ARIMA results justify it |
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

| Series | What is forecast and scored | What models work on |
|---|---|---|
| Real GDP | Quarterly change, 100 × log, seasonally adjusted | The same |
| Prices | 12-month change, 100 × log, unadjusted | Monthly changes, then added up over 12 months. The airline model uses the log price level |
| Unemployment | The published rate | The same |

- **100 × log is close to a percentage, not equal to it.** A rise of 2% is 1.98, and one of 10% is 9.53.
- Forecasts and outcomes pass through the same function, so they cannot be in different units.
- Growth rates are computed within one vintage only.
- Every sample starts in 1960, or later if the data do. One OECD edition begins in 1955, and would otherwise change the mean for that date alone.
- Unit-root tests (ADF and KPSS together) are planned as diagnostics. They will not choose the specification automatically, because they have low power in short samples.
- Outliers are not removed by default. Any exclusion is declared before results are seen.

**A month that was never collected.** US prices and unemployment for October 2025 are missing.

- It is never an outcome. US 12-month inflation cannot be scored for October 2025 or October 2026.
- It never counts as a past error when an interval is built.
- If a forecast needs it as an input, the midpoint of its neighbours is used, and the stored forecast is marked `bridged`.

## 5. Forecast evidence and protocol

### Kinds of evidence

| | Pseudo-real-time backtest | Prospective forecast |
|---|---|---|
| When made | After the outcome was known to the world | Before the outcome was released |
| Data used | The vintage available at each past date | The vintage available today |
| Look-ahead in data | Prevented by `as_of(t)` | Impossible |
| Hindsight in design | **Cannot be removed.** We know about 2008, 2020 and 2022 | Removed, for models fixed before publication |
| Sample size | Decades | Grows by one quarter or month at a time |

**One named exception: the revised-data backtest (planned).** It uses today's figures for past dates, which breaks rule 2 in section 1 on purpose. Its only use is to measure how much the conventional method misstates accuracy. It is always labelled, and never supports a claim about how good a model is. To isolate revisions, it uses the same dates, models and periods as the real-time backtest. Only the values differ.

Backtests have two grades. **Vintage** means the data are as published at the time. **Assumed release date** means later data were cut back using a publication delay. The second is weaker and always says so. UK CPI before 31 March 2007 is in the second group.

### Rules for a prospective forecast (planned, phase 3)

A forecast counts as prospective only if all of these hold:

1. The model, its settings and its code version were committed before the forecast was made.
2. The forecast, its intervals and its manifest were published in a public repository **before** the outcome's official release time.
3. The publication time comes from a third party, such as the hosting service's record of the push. Git's own dates can be set by the author and are not proof.
4. Published files are never edited. A correction is a new file that names the one it replaces, and both are scored.
5. Every scheduled forecast is scored, good or bad. A missed date is recorded as missed.

Until a target has at least 20 scored prospective forecasts, we show them individually and make no accuracy claims from them.

### Backtest steps

For each forecast date `t`:

1. Build the information set with `as_of(t)`.
2. Give the model plain figures, their first date and a number of steps. It receives no object that could read more data.
3. Transform, select lags, tune and fit using those figures only.
4. Forecast every horizon, with a full predictive distribution.
5. Store the forecast with its edition, data hash, settings and code hash. Stored forecasts can be added, but not changed.
6. Only then may a separate step, which models cannot import, look up the outcome.

Steps 1 to 5, and the outcome lookup in step 6, are built. Scoring is not. Residual checks (Ljung–Box [P]) and each model's own forecast variance are built and tested on artificial data. They are not run on real data until an experiment file is committed, because they hint at accuracy.

**Window.** Expanding from 1960. A 15-year rolling window is the planned sensitivity check.

**Evaluation periods** are set by the period a forecast is *about*, not by when it was made. A forecast made in December 2019 about early 2020 belongs to 2020–21. The three are never pooled.

| Outcomes that can be scored, at each horizon [L] | 2005–2019 (main) | 2020–21 | 2022 on, so far |
|---|---|---|---|
| GDP, each country | 60 | 8 | 18 |
| US inflation | 180 | 24 | 54 |
| UK inflation, from 2007 | 154, 153, 151, 148 and 142 | 24 | 56 |
| UK unemployment | 180 | 24 | 53 |
| US unemployment | 180 | 24 | 55 |

UK inflation has fewer because OECD editions hold the right index only from March 2007. Its five figures are for horizons 0, 1, 3, 6 and 12.

**What counts as the truth?** GDP has no single true value. Four definitions are used:

| Name | Edition it is read from |
|---|---|
| `earliest` | The first one that holds the figure. OECD editions are monthly, so this is the earliest *available here*, not proven to be the first release |
| **`plus_3_months` (main)** | Three months after that. It reflects early source data but comes before most definitional changes |
| `plus_24_months` | 24 months after the period ended |
| `latest` | One named edition, so that results do not drift |

If a ranking changes with the definition, the results say so. The outcome must have the same series definition as the forecast. If there is none, the forecast is listed as "not scoreable", with the reason.

**A known objection.** Each model is fitted on one whole edition, in which older figures have been revised more than newer ones. Koenig, Dolmas and Piger (2003) argue against the most common way of estimating with real-time data. By secondary accounts, this is that way [S]. We keep it, because it uses each edition exactly as it stood, and disclose it. Their alternative may be tested later.

**The pandemic.** Dropping 2020 may be acceptable for estimating parameters but understates uncertainty when forecasting (Lenza and Primiceri [S]). v0.2 will report results with and without those observations in estimation. Volatility scaling follows if the Bayesian VAR needs it.

## 6. Evaluation (planned)

Nothing in this section is built. No forecast has been scored.

### Accuracy

| Measure | Purpose |
|---|---|
| RMSE relative to the main benchmark | Headline: below 1 means better than naive |
| Mean absolute error, and the same scaled by "no change" (MASE) | Less sensitive to extreme quarters |
| Mean error | Bias |
| CRPS and interval score | Quality of the whole predictive distribution |
| Coverage and width of 50%, 80% and 95% intervals | Whether stated uncertainty is honest |
| Probability integral transform | Shape of calibration errors |

### Significance

| Question | Rule |
|---|---|
| Were these forecasts closer? | Diebold–Mariano (1995) [P] with the small-sample correction of Harvey, Leybourne and Newbold (1997) [S]. **Only this test can support "more accurate"** |
| Do extra variables carry information? | Clark–West (2007), for nested models [P]. It can be significant even when the larger model's errors were bigger, so it supports "predictive content" only |
| How is the variance estimated? | Autocovariances up to the steps ahead minus one, equally weighted. If the result is not positive, declining (Bartlett) weights, and we say so |
| Which tests belong together? | One small family, declared in the experiment file, at the main horizon and in the main period. Holm correction applies within it |
| One-sided or two-sided? | Declared in the experiment file. Real-time against revised data is two-sided, because either may have smaller errors |
| What about 2020–21? | No tests. For forecasts 12 months ahead, the variance estimate failed in 22% of simulated samples [L] |
| Other horizons and periods? | Shown with a confidence interval and no claim of significance |

Clark and McCracken (2009) show that revisions can change the behaviour of these tests [S]. We state this limit beside every p-value, and always show the number of comparisons.

### When may we say one model is better?

Only when **all** of these hold:

1. The comparison was written in the experiment file before the run.
2. The test is significant at 5% after correcting for the number of models and configurations tried.
3. The direction is the same under all four definitions of truth.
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

Comparing the same model on two kinds of data is easier, because the two sets of errors are very alike. Two-sided 5% test, small-sample correction, 8,000 draws [L]. We do not know yet how alike they are:

| Comparison | False alarms | 5% gap found, errors 95% correlated | 5% gap found, errors 99% correlated |
|---|---|---|---|
| GDP, 1 quarter ahead | 5–6% | 15% | 53% |
| US monthly, 3 months ahead | 6% | 20% | 67% |
| Monthly, 12 months ahead | 8% | 13% | 31% |

The main GDP sample has 60 quarters. A model that is truly 10% better would be detected only about one time in three. With an error correlation of 0.9 it is 57%. This has three consequences:

1. **"Not significant" does not mean "no better".** The scorecard shows the confidence interval of the difference, not just a verdict.
2. **We cannot rank similar models.** The output groups them as "not distinguishable".
3. **Adding many models makes this worse,** which is why the model lists are short.

## 7. Uncertainty reporting

- Show 50%, 80% and 95% intervals. Never a bare number.
- **How an interval is built.** Within the edition known at the time, the model forecasts again from every earlier date. The spread of those errors sets the width. At least 40 are needed, and the fewest in practice is 63 [L].
- **The same method for every model,** benchmarks included, so that their intervals can be compared. A model that estimates also makes its past errors by estimating again at each date (section 3).
- **Shape.** A Student-t distribution, which allows for larger surprises than a normal one. The errors decide how much larger. Errors are measured from zero, so a method that is always too high gets a wider interval.
- **What it reflects:** shocks, and uncertainty about the model's parameters. **What it leaves out:** later revisions, and the choice of model. GDP intervals will therefore probably be too narrow.
- **Short samples make long-range intervals too narrow.** On artificial data where the truth is known, an 80% interval held 76% of outcomes for the UK unemployment case, with 152 months of data and 16 steps ahead. With 500 months it held 79%. The table is in [VALIDATION.md](VALIDATION.md), section 5.
- **The same holds for the models that estimate.** Their coverage is in [VALIDATION.md](VALIDATION.md), section 6.
- **Planned:** if the 80% interval historically contained the outcome 60% of the time, that figure will appear next to the forecast.
- Coverage is itself uncertain. With 60 forecasts, a perfect 80% interval would still show anything from about 70% to 90%.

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

| Risk | Safeguard | State |
|---|---|---|
| Look-ahead bias | Information sets, plus planted-value tests | Built |
| Hidden definition changes | Identity check of each series against its national source | Built |
| Backtests mistaken for forecasts | Evidence label on every stored forecast, table and chart | Built for stored forecasts |
| Choosing a model after seeing results | Experiment file committed before the run; changes appear in history | Planned |
| Hidden trials | Every run is logged and counted in the report | Planned |
| Spurious regression | No level regressions on trending data without a cointegration argument | Planned |
| Over-reading small differences | "Not distinguishable" grouping | Planned |
| Unstable relationships | Results by sub-period, always | Periods built, results planned |
| Causal wording | Banned words checked in report templates: "causes", "drives", "impact of" | Planned |
| Cherry-picked truth | Four truth definitions, with the main one fixed here | Built |

## 11. Language models

Language models **do not produce forecasts** in MacroTelos and never take part in historical backtests. The machine learning models in section 3 are different: they learn only from the data we give them at each origin.

Work by Lopez-Lira, Tang and Zhu argues that forecasting skill cannot be identified for periods inside a model's training data, because it may simply recall the outcome [S]. Sarkar and Vafa document the same leakage [S]. A language model "backtest" for 2022 tells us nothing.

If language model forecasts are ever studied, only forecasts archived **before** the outcome was published would count.

## 12. Experiment specification (planned)

Each experiment will be a committed file. Its hash will appear in every output. A file with a missing or unknown setting will be rejected, so that nothing can be changed later and look as if it had been declared.

```yaml
id: example-only
evidence: pseudo_real_time_vintage
target: GBR.gdp
periods: {first: 2005Q1, last: 2019Q4}   # the periods forecast, not the dates of forecasting
horizons: [0, 1, 2, 4]
main_horizon: 1
window: {kind: expanding, history_from: 1960}
models: [rolling_mean, historical_mean, no_change, ar_bic]
main_benchmark: rolling_mean
lags: {most: 4, choose_by: bic}
interval: {shape: student_t, fewest_errors: 40, figures_before_errors: 40}
uncollected_period: midpoint_as_input_only
outcomes: {main: plus_3_months, checks: [earliest, plus_24_months, latest], latest_edition: 2026-12}
test: {name: diebold_mariano, sides: 2, level: 0.05, variance: rectangular_then_bartlett, family: main_horizon}
metrics: [rmse, mae, mase, bias, crps, interval_score, coverage]
seed: 20261220
```

## 13. Corrections made before building

A review on 20 December 2026 found 12 problems in the first version of this design. No forecast had been made with it. All are corrected above.

| # | Problem | Correction |
|---|---|---|
| 1 | The main sample was defined by when a forecast was made, which let in pandemic outcomes | Defined by the period it is about. **Built** |
| 2 | Intervals relied on past real-time errors, and few exist at first | Errors are found within each edition. **Built** |
| 3 | Two inflation benchmarks were the same model | One replaced by the base effect. **Built** |
| 4 | Models were applied to 12-month rates, whose months overlap | Model monthly changes, then add them up. **Built** |
| 5 | Models mixing quarterly and monthly data had no stated frequency | Each model states its target, frequency and horizons. **Built** for single-series models |
| 6 | Counting from the last published figure scored some outcomes twice, and called past months forecasts | Horizons count from the forecast date. **Built** |
| 7 | The variance method and the family of tests were not stated | Both are fixed in section 6. Planned |
| 8 | Tests on 2020–21 were not ruled out | Ruled out. Planned |
| 9 | Clark–West was treated as a test of accuracy | It supports "predictive content" only. Planned |
| 10 | No rule for a month that was never collected | Stated in section 4. **Built** |
| 11 | Short-range inflation forecasts looked skilful because most months were known | The main benchmark knows the same months. **Built** |
| 12 | Experiment files left out settings that change results | Every setting is required. Each stored forecast already holds its model's settings. The files are planned |

Statements marked **[K]** have not been checked against a source. Those that define a test or a model must be checked before they are used.

## 14. References

- Stark and Croushore (2002), [Forecasting with a Real-Time Data Set for Macroeconomists](https://econpapers.repec.org/RePEc:fip:fedpwp:01-10), *Journal of Macroeconomics* 24(4). They already showed that errors can look smaller on latest-available data, so that question is not new [S]
- Koenig, Dolmas and Piger (2003), [The Use and Abuse of Real-Time Data in Economic Forecasting](https://www.federalreserve.gov/pubs/ifdp/2000/684/default.htm), *Review of Economics and Statistics* 85(3)
- Croushore (2011), [Frontiers of Real-Time Data Analysis](https://ideas.repec.org/a/aea/jeclit/v49y2011i1p72-100.html), *Journal of Economic Literature* 49(1)
- Atkeson and Ohanian (2001), discussed in [Stock and Watson (2008)](https://www.nber.org/papers/w14322.pdf)
- Stock and Watson (2007), [Why Has U.S. Inflation Become Harder to Forecast?](https://www.nber.org/papers/w12324)
- Faust and Wright (2013), [Forecasting Inflation](https://ideas.repec.org/h/eee/ecofch/2-2.html). Survey forecasts beat models, often by a wide margin [S], so surveys are a priority benchmark once their terms are confirmed
- Clark and McCracken (2009), [Tests of Equal Predictive Ability with Real-Time Data](https://ideas.repec.org/r/fip/fedlwp/2008-029.html)
- Clark and West (2007), Approximately normal tests for equal predictive accuracy in nested models, *Journal of Econometrics* 138(1). [doi:10.1016/j.jeconom.2006.05.023](https://doi.org/10.1016/j.jeconom.2006.05.023) [P]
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

**For the single-series models, and the test of accuracy** [P, except where marked]:

- Box, Jenkins, Reinsel and Ljung (2015), *Time Series Analysis: Forecasting and Control*, 5th edition, Wiley
- Diebold and Mariano (1995), Comparing predictive accuracy, *Journal of Business & Economic Statistics* 13(3). [doi:10.1080/07350015.1995.10524599](https://doi.org/10.1080/07350015.1995.10524599)
- Durbin and Koopman (2012), *Time Series Analysis by State Space Methods*, 2nd edition, Oxford University Press
- Gardner and McKenzie (1985), Forecasting trends in time series, *Management Science* 31(10). [doi:10.1287/mnsc.31.10.1237](https://doi.org/10.1287/mnsc.31.10.1237)
- Hamilton (1994), *Time Series Analysis*, Princeton University Press
- Harvey, Leybourne and Newbold (1997), Testing the equality of prediction mean squared errors, *International Journal of Forecasting* 13(2). [doi:10.1016/S0169-2070(96)00719-4](https://doi.org/10.1016/S0169-2070(96)00719-4) [S for the correction itself]
- Hyndman and Athanasopoulos (2021), [Forecasting: Principles and Practice](https://otexts.com/fpp3/), 3rd edition, OTexts
- Hyndman, Koehler, Snyder and Grose (2002), A state space framework for automatic forecasting using exponential smoothing methods, *International Journal of Forecasting* 18(3). [doi:10.1016/S0169-2070(01)00110-8](https://doi.org/10.1016/S0169-2070(01)00110-8)
- Ljung and Box (1978), On a measure of lack of fit in time series models, *Biometrika* 65(2). [doi:10.1093/biomet/65.2.297](https://doi.org/10.1093/biomet/65.2.297)
- Schwarz (1978), Estimating the dimension of a model, *Annals of Statistics* 6(2). [doi:10.1214/aos/1176344136](https://doi.org/10.1214/aos/1176344136)
- Seabold and Perktold (2010), Statsmodels: econometric and statistical modeling with Python. [doi:10.25080/Majora-92bf1922-011](https://doi.org/10.25080/Majora-92bf1922-011)
