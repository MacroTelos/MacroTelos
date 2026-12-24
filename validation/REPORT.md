# Validation report: the models that estimate

This file is written by a program, from one run on **artificial data only**. It says whether the
software does what the methodology says. It says nothing about how well any model forecasts a real
economy, and holds no real figure.

**16 of 18 criteria met, 1 not met, 1 not judged
from this run.** They were approved before the models were built.

## Source and computer

|  |  |
| --- | --- |
| Source commit | `fbfd543a9fe9ddb0a4f2d53253c0426bd597f4a2`, with no uncommitted changes |
| MacroTelos | 0.1.0 |
| Python | CPython 3.12.16 |
| Operating system | Darwin 25.5.0 |
| Processor type | arm64 |
| Run | 2026-12-23T17:07:15+00:00 (UTC), 5.2 hours |
| Fits judged | 5,200 |
| Failed | 0 |
| Retried | 0 |

## Criteria

| # | Criterion | Result | Evidence |
| --- | --- | --- | --- |
| 1 | AR coefficients match the library within 1e-6 | Met | Largest difference 3.7e-15, over 1,200 series |
| 2 | The BIC lag equals the library's in all 1,200 series | Met | 1,200 of 1,200 lags are the same |
| 3 | BIC finds the true lag in at least 90% of 1,000 series, in two settings | Met | 96.1% and 93.9%. The weak setting, reported only: 73.2% |
| 4 | Nothing published later changes a forecast, or a past position | Met | 0 of 28,000 forecasts changed, over 1,000 histories. Position test at every past date: 18 of 18 tests passed |
| 5 | At least 99% of fits converge and meet R1 to R4. A failure counts | Met | Airline 100.0%, ARMA(1,1) 100.0%, Damped trend 100.0%, of 200 series each |
| 6 | Forecasts, Ljung–Box and forecast variances match the library within 1e-10 | Met | 18 of 18 tests passed |
| 7 | Log and 100 x log units give the same parameters within 1e-4 | Met | 0 of 1,000 series over the limit. Largest 1.2e-08 |
| 8 | (a) At most 1% of fits fail. (b) No converged fit breaks R1 to R4 | Met | (a) 0 of 5,200 fits failed. The worst group: 0.0%. (b) 0 of 5,200 converged fits break a requirement, and 0 of 680 with two hills side by side |
| 9 | Running again gives an identical file, byte for byte | Met | 1 different file(s) with 1 and 3 process(es). Same estimate twice: 1 of 1 tests passed |
| 10 | The forecast is the same for every refitting schedule, and past errors equal plain refitting at every date | Met | 12 of 12 tests passed |
| 11 | 80% intervals hold 78–82% and 95% intervals 94–96%, 500 figures | Met | 6 of 6 cases within limits |
| 12 | Every planted fault is caught | Met | 16 of 16 caught |
| 13 | Every failure is recorded, at its exact date | Met | Artificial: 330 made + 0 failed + 0 not run = 330 planned. Planted failures: 57 of 57 tests passed. Real: 22,130 made + 0 failed + 760 not run = 22,890 |
| 14 | Results agree within 5e-7 on three kinds of computer | Not judged here | One computer cannot show this. GitHub's checks compare the numbers on all three |
| 15 | No accuracy on real data | Met | No part of this run compares a real forecast with an outcome |
| 16 | Types, lint, import rules, coverage, no network, audit | **Not met** | Failed: audit. 631 tests, coverage 98.2% |
| 17 | Every planted silent failure is caught | Met | 1,703 of 1,703 caught, and 1,703 put right by the procedure. 0 of 300 correct estimates refused |
| 18 | Step 2A's reference numbers and stored files are unchanged | Met | Reference file, and opening an old file: 2 of 2 tests passed. Stored: 10,434 of 10,434 the same |

## Fits against the reference (criteria 5 and 8)

| Model | Figures | Criterion | Series | Failed | Retried | At a limit | Weak | Library short | R1 | R2 | R3 | R4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Airline | 72 | 8(a), shortest past sample | 200 | 0 | 0 | 73 | 2 | 74 | 2.2e-10 | 6.0e-10 | 2.4e-07 | 9.0e-08 |
| Airline | 230 | 8(a) | 1,000 | 0 | 0 | 248 | 0 | 301 | 5.3e-09 | 6.3e-09 | 3.4e-07 | 1.8e-07 |
| Airline | 300 | 5 | 200 | 0 | 0 | 40 | 0 | 57 | 7.9e-09 | 7.9e-09 | 9.5e-08 | 2.4e-07 |
| Airline | 456 | 8(a) | 1,000 | 0 | 0 | 179 | 0 | 283 | 1.2e-08 | 1.2e-08 | 6.5e-08 | 3.5e-07 |
| ARMA(1,1) | 40 | 8(a), shortest past sample | 200 | 0 | 0 | 81 | 4 | 76 | 2.8e-14 | 5.0e-14 | 5.7e-08 | 3.6e-08 |
| ARMA(1,1) | 176 | 8(a) | 500 | 0 | 0 | 105 | 2 | 129 | 1.1e-12 | 6.8e-13 | 8.7e-08 | 7.6e-08 |
| ARMA(1,1) | 200 | 5 | 200 | 0 | 0 | 46 | 0 | 55 | 2.3e-13 | 3.1e-13 | 6.0e-08 | 3.9e-08 |
| ARMA(1,1) | 266 | 8(a) | 500 | 0 | 0 | 96 | 2 | 136 | 4.0e-13 | 7.1e-13 | 1.1e-07 | 6.1e-08 |
| Damped trend | 60 | 8(a), shortest past sample | 200 | 0 | 0 | 165 | 8 | 21 | 6.5e-09 | 4.3e-09 | 2.0e-06 | 4.6e-05 |
| Damped trend | 138 | 8(a) | 500 | 0 | 0 | 295 | 6 | 40 | 2.5e-10 | 9.7e-11 | 3.0e-06 | 3.8e-05 |
| Damped trend | 250 | 5 | 200 | 0 | 0 | 103 | 2 | 10 | 1.8e-10 | 5.8e-11 | 2.6e-06 | 1.2e-05 |
| Damped trend | 412 | 8(a) | 500 | 0 | 0 | 202 | 0 | 33 | 2.4e-10 | 1.2e-10 | 4.5e-06 | 1.4e-05 |

- **Failed** fits are never used. **Retried** counts every fit that needed the second method.
- **Library short** counts series where the library's own answer missed more than 1e-6 of
  log-likelihood. The procedure put these right.
- **R1 to R4** are the worst values found, against limits of 1e-06, 1e-06,
  0.0001 and 0.001. R3 leaves out weakly identified fits, as approved.
- **A rule was clarified after results were seen.** In the first full run, 3 of the 5,200 fits
  broke R3. All were damped-trend fits to 60 figures with alpha at zero. The ratio of beta to
  alpha then changes nothing, but the label missed it, because that ratio was at a limit too.
  Such fits are now labelled weakly identified, so R3 leaves them out. The project owner approved
  this. No limit, estimate or forecast changed, and R1, R2 and R4 still apply to these fits.

### Every fit with something to note

8 in all.

| Series | Seed | What was noted |
| --- | --- | --- |
| Damped trend (0.3, 0.1, 0.9), heavy, 60 figures | [3201, 19] | weakly identified, parameters differ by 6.5e-01 |
| Damped trend (0.3, 0.1, 0.9), normal, 60 figures | [3201, 54] | weakly identified, parameters differ by 1.7e-02 |
| Damped trend (0.3, 0.1, 0.9), heavy, 60 figures | [3201, 69] | weakly identified, parameters differ by 4.7e-01 |
| Damped trend (0.3, 0.1, 0.9), normal, 60 figures | [3201, 84] | weakly identified, parameters differ by 6.2e-04 |
| Damped trend (0.3, 0.1, 0.9), normal, 60 figures | [3201, 124] | weakly identified, parameters differ by 7.3e-01 |
| Damped trend (0.3, 0.1, 0.9), heavy, 60 figures | [3201, 129] | weakly identified, parameters differ by 9.9e-01 |
| Damped trend (0.3, 0.1, 0.9), heavy, 60 figures | [3201, 139] | weakly identified, parameters differ by 4.0e-01 |
| Damped trend (0.3, 0.1, 0.9), heavy, 412 figures | [3201, 269] | reference short |

## Two hills side by side

**This part was added after results were seen.** The second full run met criteria 8
and 17. But a comparison outside the approved tests, made to check the coverage shortcut, found a
damped-trend fit that was 0.00086 of log-likelihood short, and nothing had refused it. The
procedure left out any grid peak beside its answer so far, and took it for the same hill. There it
was a second hill, and the higher one.

The procedure now climbs from every peak within 2 points of the best, and also along a limit from
any peak that lies on one. The project owner approved the correction. No limit changed.

So this part looks for samples where two tops lie close together, and gives each one to the
independent reference. A requirement broken here also fails criterion 8(b).

| Source | Series | Samples looked at | Judged | With two close tops | Failed | Retried | Break a requirement | R1 | R4 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Airline, past dates of ordinary series | 200 | 9,200 | 0 | 0 | 0 | 0 | 0 | – | – |
| ARMA(1,1), past dates of ordinary series | 200 | 9,150 | 17 | 17 | 0 | 0 | 0 | 2.0e-13 | 2.6e-08 |
| Damped trend, past dates of ordinary series | 200 | 13,435 | 63 | 63 | 0 | 0 | 0 | 4.2e-10 | 4.8e-06 |
| Damped trend, small changes to the series that was found | 600 | 600 | 600 | 171 | 0 | 0 | 0 | 9.3e-11 | 3.2e-05 |

## Planted silent failures (criterion 17)

| Model | Planted | Trials | Short by over 1e-6 | Caught | Put right | Refused |
| --- | --- | --- | --- | --- | --- | --- |
| Airline | nothing planted | 100 | 0 | 0 | 0 | 0 |
| Airline | stopped after 1 | 100 | 100 | 100 | 100 | – |
| Airline | stopped after 3 | 100 | 76 | 76 | 76 | – |
| Airline | log units, variance searched | 100 | 100 | 100 | 100 | – |
| Airline | moved, short by 1e-06 | 100 | 100 | 100 | 100 | – |
| Airline | moved, short by 1e-05 | 100 | 100 | 100 | 100 | – |
| Airline | moved, short by 0.001 | 100 | 100 | 100 | 100 | – |
| ARMA(1,1) | nothing planted | 100 | 0 | 0 | 0 | 0 |
| ARMA(1,1) | stopped after 1 | 100 | 100 | 100 | 100 | – |
| ARMA(1,1) | stopped after 3 | 100 | 100 | 100 | 100 | – |
| ARMA(1,1) | moved, short by 1e-06 | 100 | 100 | 100 | 100 | – |
| ARMA(1,1) | moved, short by 1e-05 | 100 | 100 | 100 | 100 | – |
| ARMA(1,1) | moved, short by 0.001 | 100 | 100 | 100 | 100 | – |
| ARMA(1,1) | lower hill | 114 | 114 | 114 | 114 | – |
| Damped trend | nothing planted | 100 | 0 | 0 | 0 | 0 |
| Damped trend | stopped after 1 | 100 | 99 | 99 | 99 | – |
| Damped trend | stopped after 3 | 100 | 99 | 99 | 99 | – |
| Damped trend | moved, short by 1e-06 | 100 | 100 | 100 | 100 | – |
| Damped trend | moved, short by 1e-05 | 100 | 100 | 100 | 100 | – |
| Damped trend | moved, short by 0.001 | 100 | 100 | 100 | 100 | – |
| Damped trend | lower hill | 15 | 15 | 15 | 15 | – |

## Interval coverage (criterion 11)

| Model | Target | Figures | Steps | Draws | 80% | 95% | Refused | In limits |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| airline | index | 500 | 5 | 5,000 | 80.4% | 95.6% | 0 | yes |
| ar_bic | index | 500 | 5 | 5,000 | 80.6% | 95.4% | 0 | yes |
| ar_bic | level | 500 | 2 | 5,000 | 79.3% | 95.1% | 0 | yes |
| ar_bic | rate | 500 | 7 | 5,000 | 79.2% | 95.2% | 0 | yes |
| arma_11 | level | 500 | 2 | 5,000 | 80.3% | 94.9% | 0 | yes |
| damped_trend | rate | 500 | 7 | 5,000 | 79.2% | 95.3% | 0 | yes |
| airline | index | 229 | 5 | 5,000 | 79.7% | 95.2% | 0 | yes, reported only |
| airline | index | 229 | 14 | 5,000 | 78.6% | 94.4% | 0 | yes, reported only |
| ar_bic | index | 229 | 5 | 5,000 | 78.6% | 95.4% | 0 | yes, reported only |
| ar_bic | index | 229 | 14 | 5,000 | 78.5% | 94.0% | 0 | **no**, reported only |
| ar_bic | level | 176 | 5 | 5,000 | 79.4% | 95.5% | 0 | yes, reported only |
| ar_bic | level | 179 | 2 | 5,000 | 80.3% | 96.2% | 0 | **no**, reported only |
| ar_bic | rate | 138 | 16 | 5,000 | 79.3% | 94.9% | 0 | yes, reported only |
| ar_bic | rate | 147 | 7 | 5,000 | 79.6% | 94.9% | 0 | yes, reported only |
| arma_11 | level | 176 | 5 | 5,000 | 79.0% | 94.9% | 0 | yes, reported only |
| arma_11 | level | 179 | 2 | 5,000 | 79.7% | 95.5% | 0 | yes, reported only |
| damped_trend | rate | 138 | 16 | 5,000 | 75.6% | 91.9% | 0 | **no**, reported only |
| damped_trend | rate | 147 | 7 | 5,000 | 77.6% | 94.6% | 0 | **no**, reported only |

Fitting every past date through the library would take about 60 hours of computer time for the
airline model alone. So these draws estimate all past dates in one sweep, with our own likelihood
(validation/fast.py). On 120 other series, both ways were run. The largest
difference in a past forecast was 2.4e-02, and in an interval 5.6e-05 of its width.
The same intervals held the truth in 120 of 120.

## Planted faults in the code (criterion 12)

| # | Fault | Caught | By |
| --- | --- | --- | --- |
| 1 | The AR lag is chosen on the whole edition and used for every past error | yes | `tests/unit/test_estimated.py::test_every_past_forecast_equals_the_one_from_an_edition_cut_there[1-ar_bic-index]` |
| 2 | Parameters are estimated on the whole edition and used for past errors | yes | `tests/unit/test_estimated.py::test_every_past_forecast_equals_the_one_from_an_edition_cut_there[1-damped_trend-rate]` |
| 3 | Fitting dates are counted from the start, so the forecast uses old parameters | yes | `tests/unit/test_estimated.py::test_the_schedule_never_changes_the_forecast_itself[arma_11-level]` |
| 4 | A fit starts from the answer of a later fit in the same edition | yes | `tests/unit/test_estimated.py::test_every_past_forecast_equals_the_one_from_an_edition_cut_there[1-airline-index]` |
| 5 | Figures are scaled by the spread of the whole edition | yes | `tests/unit/test_estimated.py::test_every_past_forecast_equals_the_one_from_an_edition_cut_there[1-damped_trend-rate]` |
| 6 | A model reads outcomes to choose a setting | yes | `Models receive plain figures and can reach neither data nor outcomes BROKEN` |
| 7 | The 12-month change is taken over 11 months | yes | `tests/unit/test_estimated.py::test_a_steady_pattern_gives_its_own_twelve_month_change[ar_bic]` |
| 8 | Figures are fitted in log units but reported as 100 x log | yes | `tests/unit/test_estimated.py::test_a_steady_pattern_gives_its_own_twelve_month_change[ar_bic]` |
| 9 | The library stops after one step, without a warning, and nothing checks its answer | yes | `tests/econometrics/test_estimation.py::test_a_converged_fit_meets_every_requirement[airline]` |
| 10 | The retry starts from random values | yes | `tests/econometrics/test_estimation.py::test_the_retry_rescues_a_fit_and_is_recorded` |
| 11 | A failed fit on the forecast date quietly keeps old parameters | yes | `tests/unit/test_failures.py::test_a_failure_at_the_forecast_date_gives_no_forecast[1-ar_bic-level]` |
| 12 | The interval uses in-sample residuals in place of past forecast errors | yes | `tests/statistical/test_coverage_estimated.py::test_intervals_hold_what_they_claim[ar_bic]` |
| 13 | The library's hill is accepted and no other is explored | yes | `tests/econometrics/test_estimation.py::test_a_converged_fit_meets_every_requirement[arma]` |
| 14 | A past date uses earlier parameters, and this is not recorded | yes | `tests/unit/test_failures.py::test_the_record_equals_the_planted_failures_exactly[1-1-ar_bic-level]` |
| 15 | A grid peak beside the answer so far is taken for the same hill, and not climbed | yes | `tests/econometrics/test_estimation.py::test_the_series_that_showed_two_hills_side_by_side` |
| 16 | A peak on a limit is climbed freely, and never along the limit | yes | `tests/econometrics/test_estimation.py::test_a_top_on_a_limit_with_a_dip_side_by_side` |

## Forecasts from the artificial economy (criteria 9 and 13)

| Model and target | Made | Not made | At a limit | Weak | Retried | Past fits | Past retried | Past failed | Past dates on earlier parameters | Past dates with none |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| airline, GBR.cpi | 15 | 0 | 0 | 0 | 0 | 877 | 0 | 0 | 0 | 0 |
| airline, USA.cpi | 15 | 0 | 10 | 0 | 0 | 1,876 | 0 | 0 | 0 | 0 |
| ar_bic, GBR.cpi | 15 | 0 | 0 | 0 | 0 | 877 | 0 | 0 | 0 | 0 |
| ar_bic, GBR.gdp | 12 | 0 | 0 | 0 | 0 | 576 | 0 | 0 | 0 | 0 |
| ar_bic, GBR.unemployment | 15 | 0 | 0 | 0 | 0 | 744 | 0 | 0 | 0 | 0 |
| ar_bic, USA.cpi | 15 | 0 | 0 | 0 | 0 | 1,876 | 0 | 0 | 0 | 0 |
| ar_bic, USA.gdp | 12 | 0 | 0 | 0 | 0 | 576 | 0 | 0 | 0 | 0 |
| ar_bic, USA.unemployment | 15 | 0 | 0 | 0 | 0 | 1,916 | 0 | 0 | 0 | 0 |
| arma_11, GBR.gdp | 12 | 0 | 0 | 0 | 0 | 576 | 0 | 0 | 0 | 0 |
| arma_11, USA.gdp | 12 | 0 | 0 | 0 | 0 | 576 | 0 | 0 | 0 | 0 |
| base_effect, GBR.cpi | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| base_effect, USA.cpi | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| damped_trend, GBR.unemployment | 15 | 0 | 15 | 0 | 0 | 744 | 0 | 0 | 0 | 0 |
| damped_trend, USA.unemployment | 15 | 0 | 15 | 0 | 0 | 1,916 | 0 | 0 | 0 | 0 |
| historical_mean, GBR.gdp | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| historical_mean, USA.gdp | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, GBR.cpi | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, GBR.gdp | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, GBR.unemployment | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, USA.cpi | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, USA.gdp | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, USA.unemployment | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rolling_mean, GBR.gdp | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rolling_mean, USA.gdp | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Forecasts from real data: counts only (criterion 13)

22,890 stored forecasts, for 275 dates from 2004-01-31 to
2026-11-30. None has been compared with an outcome.

| Model and target | Made | Not made | At a limit | Weak | Retried | Past fits | Past retried | Past failed | Past dates on earlier parameters | Past dates with none |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| airline, GBR.cpi | 1,185 | 190 | 0 | 0 | 0 | 65,144 | 0 | 0 | 0 | 0 |
| airline, USA.cpi | 1,375 | 0 | 0 | 0 | 0 | 162,488 | 0 | 0 | 0 | 0 |
| ar_bic, GBR.cpi | 1,185 | 190 | 0 | 0 | 0 | 65,144 | 0 | 0 | 0 | 0 |
| ar_bic, GBR.gdp | 364 | 0 | 0 | 0 | 0 | 16,380 | 0 | 0 | 0 | 0 |
| ar_bic, GBR.unemployment | 1,375 | 0 | 0 | 0 | 0 | 58,288 | 0 | 0 | 0 | 0 |
| ar_bic, USA.cpi | 1,375 | 0 | 0 | 0 | 0 | 162,488 | 0 | 0 | 0 | 0 |
| ar_bic, USA.gdp | 364 | 0 | 0 | 0 | 0 | 16,378 | 0 | 0 | 0 | 0 |
| ar_bic, USA.unemployment | 1,375 | 0 | 0 | 0 | 0 | 166,088 | 0 | 0 | 0 | 0 |
| arma_11, GBR.gdp | 364 | 0 | 88 | 0 | 0 | 16,380 | 0 | 0 | 0 | 0 |
| arma_11, USA.gdp | 364 | 0 | 0 | 0 | 0 | 16,378 | 0 | 0 | 0 | 0 |
| base_effect, GBR.cpi | 1,185 | 190 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| base_effect, USA.cpi | 1,375 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| damped_trend, GBR.unemployment | 1,375 | 0 | 985 | 0 | 0 | 58,288 | 0 | 0 | 0 | 0 |
| damped_trend, USA.unemployment | 1,375 | 0 | 390 | 0 | 0 | 166,088 | 0 | 0 | 0 | 0 |
| historical_mean, GBR.gdp | 364 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| historical_mean, USA.gdp | 364 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, GBR.cpi | 1,185 | 190 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, GBR.gdp | 364 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, GBR.unemployment | 1,375 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, USA.cpi | 1,375 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, USA.gdp | 364 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| no_change, USA.unemployment | 1,375 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rolling_mean, GBR.gdp | 364 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| rolling_mean, USA.gdp | 364 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

| Model and target | Why no forecast was made | Forecasts |
| --- | --- | --- |
| airline, GBR.cpi | Nothing is stored for that was known on Available: | 190 |
| ar_bic, GBR.cpi | Nothing is stored for that was known on Available: | 190 |
| base_effect, GBR.cpi | Nothing is stored for that was known on Available: | 190 |
| no_change, GBR.cpi | Nothing is stored for that was known on Available: | 190 |

## Time taken

| Part | Jobs | Processes | Seconds |
| --- | --- | --- | --- |
| lags | 4,200 | 8 | 5 |
| fits | 5,200 | 8 | 1,118 |
| close | 1,200 | 8 | 144 |
| planted | 300 | 8 | 52 |
| units | 1,000 | 8 | 50 |
| histories | 1,000 | 8 | 2,845 |
| coverage | 1,800 | 8 | 11,842 |
| ways | 120 | 8 | 1,070 |
| faults | 1 | 1 | 197 |
| repeat | 2 | 1 | 720 |
| suite | 1 | 1 | 581 |
| stored | 1 | 1 | 12 |

## Settings and seeds

Everything below was fixed before the run. No seed was used in design.

```json
{
 "lags": {
  "seed": 3101,
  "against_library": 400,
  "true_lag": 1000
 },
 "fits": {
  "seed": 3201,
  "criterion_5": {
   "series": 200,
   "airline": 300,
   "arma": 200,
   "damped": 250
  },
  "criterion_8": [
   {
    "kind": "airline",
    "figures": 230,
    "series": 1000
   },
   {
    "kind": "airline",
    "figures": 456,
    "series": 1000
   },
   {
    "kind": "arma",
    "figures": 176,
    "series": 500
   },
   {
    "kind": "arma",
    "figures": 266,
    "series": 500
   },
   {
    "kind": "damped",
    "figures": 138,
    "series": 500
   },
   {
    "kind": "damped",
    "figures": 412,
    "series": 500
   }
  ],
  "shortest_for_a_past_date": {
   "series": 200,
   "airline": 72,
   "arma": 40,
   "damped": 60
  }
 },
 "close": {
  "seed": 3801,
  "series": 200,
  "airline": 300,
  "arma": 266,
  "damped": 412,
  "every": 5,
  "most_cases_a_series": 3,
  "variants": 200,
  "noise": [
   0.01,
   0.03,
   0.1
  ]
 },
 "planted": {
  "seed": 3301,
  "series": 100,
  "airline": 230,
  "arma": 176,
  "damped": 138
 },
 "units": {
  "seed": 3401,
  "series": 200,
  "airline": 230,
  "arma": 176,
  "damped": 138,
  "ar_quarterly": 176,
  "ar_monthly": 230
 },
 "histories": {
  "seed": 3501,
  "histories": 1000
 },
 "coverage": {
  "seed": 3601,
  "draws": 5000,
  "judged": [
   [
    "ar_bic",
    "level",
    500,
    2
   ],
   [
    "ar_bic",
    "index",
    500,
    5
   ],
   [
    "ar_bic",
    "rate",
    500,
    7
   ],
   [
    "arma_11",
    "level",
    500,
    2
   ],
   [
    "airline",
    "index",
    500,
    5
   ],
   [
    "damped_trend",
    "rate",
    500,
    7
   ]
  ],
  "reported_only": [
   [
    "ar_bic",
    "level",
    179,
    2
   ],
   [
    "ar_bic",
    "index",
    229,
    5
   ],
   [
    "ar_bic",
    "rate",
    147,
    7
   ],
   [
    "arma_11",
    "level",
    179,
    2
   ],
   [
    "airline",
    "index",
    229,
    5
   ],
   [
    "damped_trend",
    "rate",
    147,
    7
   ],
   [
    "ar_bic",
    "level",
    176,
    5
   ],
   [
    "ar_bic",
    "index",
    229,
    14
   ],
   [
    "ar_bic",
    "rate",
    138,
    16
   ],
   [
    "arma_11",
    "level",
    176,
    5
   ],
   [
    "airline",
    "index",
    229,
    14
   ],
   [
    "damped_trend",
    "rate",
    138,
    16
   ]
  ]
 },
 "ways": {
  "seed": 3701,
  "series": 40,
  "figures": [
   500,
   229
  ]
 },
 "repeat": {
  "dates": [
   "2010-06-30",
   "2018-06-30",
   "2026-06-30"
  ],
  "processes": [
   1,
   3
  ]
 }
}
```

## Run it again

```bash
git checkout fbfd543a9fe9ddb0a4f2d53253c0426bd597f4a2
uv sync --locked
uv run python -m validation.run
uv run python -m validation.report
```

The numbers should be the same on the same kind of computer, apart from the times. The part `stored` needs the real data, and is left out unless named.

## Versions

<details>
<summary>Every installed package</summary>

| Package | Version |
| --- | --- |
| annotated-doc | 0.0.7 |
| annotated-types | 0.8.0 |
| anyio | 4.16.0 |
| ast_serialize | 0.13.1 |
| boolean.py | 5.0 |
| cachecontrol | 0.15.0 |
| certifi | 2026.11.20 |
| charset-normalizer | 3.5.3 |
| click | 8.5.1 |
| contourpy | 1.4.0 |
| coverage | 7.18.0 |
| cycler | 0.12.1 |
| cyclonedx-python-lib | 11.14.0 |
| defusedxml | 0.7.1 |
| duckdb | 2.0.1 |
| execnet | 2.1.2 |
| filelock | 4.7.0 |
| fonttools | 4.69.1 |
| formulaic | 1.2.2 |
| grimp | 3.21 |
| h11 | 0.16.0 |
| httpcore | 1.0.9 |
| httpx | 0.29.0 |
| hypothesis | 6.177.1 |
| idna | 3.22 |
| import-linter | 2.18 |
| iniconfig | 2.3.1 |
| interface_meta | 2.0.1 |
| kiwisolver | 1.5.1 |
| librt | 0.17.0 |
| license-expression | 30.4.4 |
| markdown-it-py | 4.4.0 |
| matplotlib | 3.11.2 |
| mdurl | 0.1.2 |
| msgpack | 1.2.4 |
| mypy | 2.5.0 |
| mypy_extensions | 1.2.0 |
| narwhals | 2.31.0 |
| numpy | 2.5.5 |
| packageurl-python | 0.17.6 |
| packaging | 26.4 |
| pandas | 3.1.2 |
| pandas-stubs | 3.1.2.261202 |
| pathspec | 1.1.1 |
| patsy | 1.0.3 |
| pillow | 13.0.0 |
| pip | 26.3.1 |
| pip-requirements-parser | 32.0.1 |
| pip_api | 0.0.35 |
| pip_audit | 2.10.1 |
| platformdirs | 4.16.0 |
| pluggy | 1.7.0 |
| py-serializable | 2.2.0 |
| pydantic | 2.14.4 |
| pydantic_core | 2.50.5 |
| pygments | 2.21.0 |
| pyparsing | 3.3.4 |
| pytest | 9.2.0 |
| pytest-cov | 7.1.0 |
| pytest-socket | 0.8.1 |
| pytest-xdist | 3.9.0 |
| python-dateutil | 4.0.0 |
| pyyaml | 6.0.5 |
| requests | 2.34.2 |
| rich | 15.0.0 |
| ruff | 0.17.8 |
| scipy | 1.18.1 |
| shellingham | 1.5.4 |
| sortedcontainers | 2.4.0 |
| statsmodels | 0.15.0 |
| tomli | 2.5.0 |
| tomli_w | 1.2.0 |
| typer | 0.29.5 |
| types-pyyaml | 6.0.12.20261220 |
| typing-inspection | 0.4.5 |
| typing_extensions | 4.16.0 |
| tzdata | 2026.6 |
| urllib3 | 2.8.1 |
| wrapt | 2.5.2 |

</details>
