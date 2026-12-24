# Validation

This page says how MacroTelos decides that its data and its forecasting code can be trusted, and shows the evidence. Sections 1 to 4 cover the data. Section 5 covers how forecasts are made and stored, and section 6 covers the models that estimate. **Nothing here is about forecast accuracy,** which has not been measured.

The warnings raised on the real data are listed in [DATA_QUALITY.md](DATA_QUALITY.md).

## 1. The rules

Every download passes these rules before anything is stored.

- **Fail:** nothing from that download is stored.
- **Warn:** it is stored, and listed in the quality report.
- **Note:** something changed, and the series catalogue already explains it.

V14 needs a second source, so it runs on its own through `macrotelos data verify`.

| Rule | Check | Result | Real case it covers |
|---|---|---|---|
| V01 | Expected columns and codes are present | Fail | Format changes |
| V02 | No duplicate keys | Fail | Repeated rows in a file |
| V03 | Values are finite and plausible: index above 0, rate from 0 to 100 | Fail | Corrupt responses |
| V04 | Status flags are known (`A`, `E`, `B`) | Fail | New codes |
| V05 | No missing period inside a series, **and the series ends where it should for its issue date** | Warn. Stored as `NULL` with status `gap_unexplained` | US consumer prices and unemployment, October 2025 |
| V06 | No value describes a period that ends after its vintage was known | Fail | Wrong dates, look-ahead |
| V07 | No monthly edition is missing | Warn | None in 335 editions |
| V08 | History does not start later than in the previous vintage | Warn. Also marked `short` if fewer years remain than the series' limit: 20, or 15 for UK consumer prices from ONS, which start in 1988 | US GDP, August 2009: 58 quarters instead of 198 a month later |
| V09 | The last period does not move backwards | Warn | UK unemployment, November 2011 |
| V10 | Levels do not jump by a factor of four | Fail, or a note if the catalogue expects it | UK GDP, September 2002: annual to quarterly rates |
| V11 | **Past growth rates do not shift as a whole** | Fail, or a note if the catalogue expects it | UK prices: RPI to CPI to CPIH |
| V12 | A new base year is detected from the figures, not from the metadata | Note | US consumer prices, October 2018 |
| V13 | A stored edition has not been rewritten by its source | Warn. Both are kept, dated by when we saw each | ONS, 19 January 2016: one index published twice in a day, the second time on a new base year |
| V14 | The series matches its national source **in every five-year block of its history**, not only lately | Fail. Warn about single odd periods, and about years with no figures to compare | An old splice hidden behind a recent match |

### How the limits for V11 were set

V11 uses the median change in past 12-month rates, or quarterly growth, between neighbouring editions, over the latest 60 months or 40 quarters they share. It was measured on every neighbouring pair of OECD editions.

| Series | Largest normal change | Known changes of definition | Fail above |
|---|---|---|---|
| Consumer prices | 0.045 pp | 1.21 pp (March 2007), 0.22 pp (June 2018) | 0.10 pp |
| Real GDP growth | 0.215 pp | None found | 0.25 pp |
| Unemployment rate | 0.16 pp | None found | 0.25 pp |

**Limitation.** These limits were chosen on the same history they are tested on, so the tests also use planted faults. Prices separate cleanly. GDP and unemployment have no known bad case, so their limits only catch large shifts, and V14 is the stronger check for them.

## 2. What a date means

- **End of day.** A date always means the end of that day in UTC. A question about 31 March 2005 uses the March 2005 edition. One about 30 March uses February's.
- **OECD.** A past edition is known from the end of the last day of its month, because OECD dates editions only to the month. This can understate what a forecaster knew, never overstate it. The current edition is known from the moment it was downloaded.
- **ONS.** ONS lists the date each version was *replaced*. The publication date is inside the file, in UK time. Version 60 of the consumer price index is listed as 21 October 2020 but was published on 16 September 2020. Using the listed date would shift every version by about a month.
- **Rewritten editions.** The newest *issue* wins, not the newest download.

## 3. Acceptance criteria for the data engine

These were written before the code, and their limits were not changed afterwards. Criterion 9 was narrowed to the history that models may read, for the reason given beside it. The numbers match the names of the tests in `tests/realdata`.

**State on 20 December 2026: 23 of 23 met.**

### Correctness

| # | Criterion | Evidence |
|---|---|---|
| 1 | In at least 1,000 generated histories, `as_of(t)` returns nothing known after `t` and never mixes vintages | Automated test |
| 2 | The OECD series, up to the December 2026 edition, load as exactly 901,946 figures and 24 gaps, in 335 editions each | Test on real data |
| 3 | The 24 gaps are October 2025 for US consumer prices and US unemployment, 12 editions each, stored as `NULL` with status `gap_unexplained` | Test on real data |
| 4 | Over all 2,004 changes from one edition to the next, V11 reacts to exactly two, UK consumer prices in March 2007 and June 2018, and the catalogue explains both | Test on real data |
| 5 | V10 finds the September 2002 change in UK GDP | Test on real data |
| 6 | From 2005, V08 warns on exactly 11 editions and marks exactly two as `short`: US GDP in August 2009 (58 quarters) and UK GDP in July 2013 (65) | Test on real data |
| 7 | US 12-month inflation changes by less than 0.1 pp, in the median, across the October 2018 change of base year | Test on real data |
| 8 | The revision table in [DATA_SOURCES.md](DATA_SOURCES.md), section 4, is reproduced within 0.01 pp | Test on real data, for the US and UK. The German rows were worked out separately, because Germany is not in the catalogue |

### Identity

| # | Criterion | Evidence |
|---|---|---|
| 9 | The latest vintage matches its national source: UK GDP growth within 0.1 pp, UK unemployment within 0.05, US unemployment within 0.15, US inflation within 0.1 | Largest gaps: 0.050, 0.000, 0.000 and 0.070 pp. **This holds over the history that models may read.** For UK unemployment that starts in April 1992, because earlier OECD figures differ from ONS by up to 1.2 pp |
| 10 | US GDP growth is compared with the US Bureau of Economic Analysis for at least 20 quarters, and differences above 0.1 pp are explained | One-off check: identical in all 266 quarters |
| 11 | For at least 20 quarters, past OECD vintages of UK GDP growth agree with ONS's real-time database within 0.1 pp, or the difference is explained | One-off check on ONS's file of 12 November 2026. Each of the 335 OECD editions was compared with the closest ONS publication from that month or the four before it. All agree within 0.1 pp over their latest 40 quarters. The closest is never more than three months old. The 85 first estimates since 2005 agree within 0.04 pp |
| 12 | ONS versions are dated from the release date inside the file | Automated test, using version 60 |

### Integrity

| # | Criterion | Evidence |
|---|---|---|
| 13 | Loading the same response twice changes nothing | Automated test |
| 14 | Rebuilding from the raw files gives identical tables | Automated test, and repeated on the real data |
| 15 | A planted fault for each of the 14 rules gives the stated result, and a failure writes nothing | Automated test |
| 16 | A source whose policy is missing, unsigned or denies storage cannot be downloaded or loaded | Automated test |

### Engineering

| # | Criterion | Evidence |
|---|---|---|
| 17 | A clean copy installs with `uv sync --locked`, and the checks on GitHub pass on Linux and macOS | **Passed on 20 December 2026** on Linux, an Apple-chip Mac and an Intel Mac. GitHub had no Apple-chip machine free at first, so that check passed on a later attempt |
| 18 | The full test suite passes with the network blocked | Automated |
| 19 | Strict type checking passes, and at least 90% of the data code is covered by tests | Automated. Coverage is 97% |
| 20 | No contact detail, key or personal path appears in a raw file, log or test file | Automated test for keys and contact details. All files are also scanned before a release |
| 21 | A full first download stays under 20 OECD requests in any hour | Test on real data. It takes three |

### Documentation

| # | Criterion | Evidence |
|---|---|---|
| 22 | The data quality report is generated from the store and lists every warning | [DATA_QUALITY.md](DATA_QUALITY.md) |
| 23 | Every test file and generated table shows its source credit | Automated tests for charts and query results. The quality report lists its sources at the top |

## 4. Further checks

- **A separate program** that shares none of the project's reading code compared every stored figure with the downloaded files. There were no differences. It is not part of this repository.
- **Planted bugs.** 15 deliberate bugs were put into a copy of the code, one at a time. The tests caught all 15. This shows that the tests can fail. It does not show that no bugs remain.

## 5. Forecasting foundations

This part makes forecasts with simple benchmark models, stores them, and finds the outcome each should be compared with. It does not score them. The criteria were approved before the code was written, and have not been changed. The methods are in [ECONOMIC_METHODOLOGY.md](ECONOMIC_METHODOLOGY.md), sections 2 to 5.

**State on 21 December 2026: 12 of 12 met.**

| # | Criterion | Evidence |
|---|---|---|
| 1 | The period, steps and nowcast label are right in at least 30 cases written by hand, including year ends and the UK unemployment delay | Automated test, 34 cases |
| 2 | The number of outcomes that can be scored matches the approved table, and every gap has a reason | Test on real data. The table is in the methodology, section 5 |
| 3 | No outcome is forecast twice at one horizon, or after it was published | Test on real data, over 10,434 planned forecasts |
| 4 | In 1,000 generated histories, changing everything published later leaves each forecast identical, for every benchmark | Automated test |
| 5 | Import rules stop a model from reaching the store, the downloader or the outcomes | Automated. Four forbidden imports were planted, and each was caught |
| 6 | Benchmarks match a second calculation within 1e-10, and no two for one target are the same model | Automated test, and a test on real data |
| 7 | On artificial data with a known truth, 80% intervals hold 78% to 82% of outcomes and 95% intervals 94% to 96%, over at least 5,000 draws | Automated test with 500 figures, at the main horizon. **It does not hold for short samples at long horizons.** See below |
| 8 | Each of the four outcome definitions reads the right edition. A change of definition, or a month never collected, is refused with a reason | Automated test |
| 9 | A stored forecast cannot be replaced or duplicated. It records its date, edition, model, version, horizon, sample, interval and data fingerprint | Automated test |
| 10 | Each planted fault is caught: later figure, later revision, wrong edition date, shifted target, growth taken twice, missing figure, duplicate record, invalid setting | Automated test |
| 11 | Results agree within 1e-6 on Linux, Apple-chip and Intel Macs. Types pass, coverage is at least 90%, and the tests need no network | **Met on 21 December 2026,** on Linux, an Apple-chip Mac and an Intel Mac. On each, all 340 tests passed with the network blocked, strict types passed and coverage was 97.7%. Each made 216 forecasts from synthetic data and compared them with a reference file written on another Apple-chip Mac. Dates, editions and data fingerprints matched exactly. The largest differences were 8.9e-16, 0 and 8.9e-16, against an allowance of 5e-7. So any two computers agree within 2e-15 |
| 12 | No accuracy figure on real data is produced | No code compares a forecast with an outcome |

**Planted bugs.** 24 deliberate bugs were put into a copy of the forecasting code, one at a time. The tests caught 23. The one they missed, accepting an assumed release date, was covered by a second check, so no wrong forecast resulted. It now has its own error and test, and is caught.

### Do the intervals hold as often as they claim?

Each benchmark was run 6,000 times on an artificial economy in which it is the right method. "Large shocks" means a Student-t distribution with 5 degrees of freedom. Each cell shows how many outcomes fell inside the 80% and 95% intervals.

| Sample | Steps ahead | Benchmark | Normal shocks | Large shocks |
|---|---|---|---|---|
| 500 figures | 2 | GDP, rolling mean | 79.2%, 94.6% | 79.6%, 95.0% |
| 500 figures | 5 | GDP, rolling mean | 79.3%, 95.6% | 80.3%, 94.7% |
| 500 figures | 5 | Prices, base effect | 80.5%, 95.5% | 80.3%, 95.0% |
| 500 figures | 14 | Prices, base effect | 79.3%, 95.0% | 79.3%, 95.0% |
| 500 figures | 7 | Unemployment, no change | 78.8%, 94.9% | 79.8%, 94.8% |
| 500 figures | 16 | Unemployment, no change | 78.8%, 94.8% | 79.1%, **93.9%** |
| 180 quarters | 5 | GDP, rolling mean | 78.8%, 94.7% | 78.7%, 94.2% |
| 229 months | 5 | Prices, base effect | 78.2%, 94.7% | 79.2%, 94.2% |
| 229 months | 14 | Prices, base effect | 78.8%, 94.8% | **77.5%, 93.6%** |
| 152 months | 7 | Unemployment, no change | 78.1%, 94.3% | 78.5%, **93.3%** |
| 152 months | 16 | Unemployment, no change | **76.4%, 92.2%** | **76.4%, 92.2%** |

- **Bold** is outside the limits in criterion 7. The figure of 93.9% was checked with 30,000 new draws, which gave about 94.5%.
- The shorter samples are the shortest real ones in use: GDP from 1960, UK prices from 1988 and UK unemployment from 1992, at the first forecast dates.
- **So the earliest UK unemployment intervals, a year ahead, are too narrow.** This will be stated beside any result that uses them.
- The simulated economies are simple. Real ones change, so real coverage may be worse.

## 6. Models that estimate

Four standard statistical models now make forecasts too: AR with BIC, ARMA(1,1), seasonal ARIMA and damped-trend smoothing. They are described in [ECONOMIC_METHODOLOGY.md](ECONOMIC_METHODOLOGY.md), section 3. The criteria and every limit were approved before the code was written.

**Everything in this section comes from artificial data, unless it says otherwise.** Nothing here says how accurate a model is on real data, or which is better. The full figures, settings, seeds and computer are in the [validation report](../validation/REPORT.md).

**One correction to that report.** Its opening says that it comes from artificial data only. That is true of every part but one: a section near the end counts the forecasts made from real data. It holds counts only, and no economic figure.

**State on 24 December 2026: 16 of 18 criteria are met.** Criterion 16 is not met, because of a security flaw in a package we depend on. Criterion 14 waits for GitHub's three computers. The figures come from the third full run, on commit `fbfd543`. The first two runs, and why they were repeated, are described below.

| # | Criterion | Result |
|---|---|---|
| 1 | AR coefficients match `statsmodels` within 1e-6 on 1,000 series | **Met.** Largest difference 4e-15 |
| 2 | The lag chosen by BIC equals the library's in 1,200 series | **Met.** 1,200 of 1,200 |
| 3 | BIC finds the true lag in at least 90% of 1,000 series, in each of two settings | **Met.** 96.1% and 93.9%. In a third, weak setting that was only to be reported: 73.2% |
| 4 | Changing everything after a date leaves its forecasts identical, in 1,000 histories. Each past forecast equals one made from data cut at that date | **Met.** 0 of 28,000 forecasts changed |
| 5 | At least 99% of 200 series per model give a converged fit that meets every requirement | **Met.** 100% for each model |
| 6 | With fixed parameters, forecasts and variances match `statsmodels` within 1e-10 | **Met** |
| 7 | Log units and 100 × log units give the same parameters within 1e-4 | **Met.** Largest difference 1.2e-8 |
| 8a | At most 1% of fits fail after the retry, for each model and length | **Met.** 0 of 5,200 failed |
| 8b | Every fit reported as converged meets every requirement, on the series tested | **Met.** 0 of 5,200, and 0 of 680 chosen to have two hills close together or to be near such a case |
| 9 | Running everything again gives an identical file | **Met** |
| 10 | Estimating every 1, 3 or 12 periods gives the same newest forecast. Past errors equal a plain re-estimation at every date | **Met** |
| 11 | With 500 figures, 80% intervals hold 78% to 82% of outcomes and 95% intervals 94% to 96%, over at least 5,000 draws | **Met.** 6 of 6 cases: 79.2% to 80.6%, and 94.9% to 95.6% |
| 12 | Every planted fault is caught | **Met.** 16 of 16 |
| 13 | Every failed fit is recorded, with the exact past dates that used older parameters | **Met.** Artificial: 330 made + 0 failed = 330 planned, and 57 of 57 tests with planted failures passed. Real: 22,130 made + 0 failed + 760 not run = 22,890 planned |
| 14 | Results agree within 5e-7 on Linux, an Apple-chip Mac and an Intel Mac | **Not judged yet.** One computer cannot show it. The automated checks on GitHub will |
| 15 | No accuracy figure on real data is produced, and no real interval widths are compared | **Met** |
| 16 | Types, lint, import rules, coverage of at least 90%, tests without a network, and the dependency audit | **Not met.** Only the audit failed. `pillow` 13.0.0, which draws the images for `matplotlib`, has a published security flaw (CVE-2026-137940) and no corrected release yet. The rest passed: 631 tests, coverage 98.2% |
| 17 | Every planted silent failure over 1e-6 is caught, and at most 1% of correct estimates are refused | **Met.** 1,703 of 1,703 caught. 0 of 300 correct estimates refused |
| 18 | Benchmark forecasts and stored records from before are unchanged | **Met.** The reference file and opening an old file: 2 of 2 tests. Stored benchmark forecasts: 10,434 of 10,434 the same |

**The requirements on one fit** compare it with a separate search that shares no code with the program: log-likelihood at most 1e-6 lower (R1), the two formulas within 1e-6 (R2), parameters within 1e-4 unless weakly identified (R3), and forecasts within 0.001 residual standard deviations (R4).

### The forecasts made from real data: counts only

**None of these forecasts has been compared with an outcome.** They cover 275 month-ends, from January 2004 to November 2026.

- **Made: 22,130.** The four new models planned 12,456 forecasts and the benchmarks 10,434.
- **Not made: 760.** All are UK inflation at the 38 month-ends before 31 March 2007, 190 for each of four models. No edition with the right index exists for those dates, so the program refuses them. See section 7.
- **Failed fits: none.** The models were also estimated 969,532 times at past dates, to measure past errors. None failed or needed a retry, so no past date used older parameters. Artificial data with planted failures, not this run, shows that failures are recorded.
- **Estimates at a limit of the allowed range** are common for the damped trend: 985 of 1,375 UK unemployment forecasts and 390 of 1,375 US ones. For ARMA it was 88 of 364 UK GDP forecasts. Such a fit is valid and is marked in the stored record, but its parameters should not be read as precise.
- **Time:** about 93 minutes on 8 processes, and 12.3 hours of computer time. This leaves out about half an hour when the computer was asleep.

### A criterion that failed, and what changed

**The first full run failed criterion 8b.** It ran on commit `40e7fd1`. 3 of its 5,200 fits missed R3. All three were damped-trend fits to 60 figures.

- **Cause.** The best alpha was zero, so the ratio of beta to alpha changed nothing. We reported a ratio of 0, and the separate search stopped at 0.65, 0.0006 and 0.73. Such a fit should be labelled weakly identified. The label missed it, because it skips any parameter at a limit, and the ratio was at its own limit of 0.
- **The estimates agreed.** Log-likelihoods were within 5e-9, and forecasts within 0.000003 residual standard deviations.
- **Correction.** A damped-trend fit with alpha at zero is now always labelled weakly identified. R3 does not apply to it. R1, R2 and R4 still do.
- **This was decided after seeing the results,** with the project owner's approval. The approved text already named the case as an example of the label, but its formula did not cover it. No limit, estimate or forecast changed.
- **The whole run was repeated** on commit `51a132d`. The first run was stopped once the fault was understood, before any coverage was measured.

### A fault that the criteria did not catch

**The second full run met criteria 8 and 17, and the procedure still had a fault.** We found it by a comparison outside the acceptance tests. Coverage is measured with a faster program than the package itself, so the run also fits 120 series with both. At one past date the two disagreed, and the package was the one that was wrong.

- **What went wrong.** The package accepted a damped-trend fit whose log-likelihood was 0.00086 below a better one. The limit is 0.000001. Its own check did not refuse it. It was one of about 12,000 past dates for that model.
- **Effect.** That past forecast moved by 0.037 percentage points, and the final interval by 0.002% of its width.
- **Cause.** The procedure left out any grid peak beside its answer so far, and took the two for one hill. Here they were two hills, closer together than the grid spacing. Criteria 8 and 17 had no series of this kind.
- **Correction.** Climb from every peak within 2 points of the best. The separate search then showed that this was not enough: in 1 of 241 series made by changing it slightly, the best answer lay on a limit with a slight dip beside it, and every free climb walked away from it. So a peak on a limit is now also climbed along that limit.
- **Tests added.** The series itself, eight variants, four ordinary series, twelve made-up cases, and the one on a limit. The old procedure fails 22 of these 26. The two mistakes were added to the planted faults, and a new part of the full run looks for close hills and gives each to the separate search.
- **What is still possible.** The same comparison found an ARMA past date where the best hill does not show on the grid. There the package was right and the faster program was wrong, by 0.024 percentage points in that past forecast and 0.006% of the interval's width. The package found the hill only from the library's starting point. **So no result here shows that the search always finds the best possible estimate.** See the remaining limit in [ECONOMIC_METHODOLOGY.md](ECONOMIC_METHODOLOGY.md), section 3.
- **This was decided after seeing results,** with the project owner's approval. No limit changed. The three models that search are now version 2.
- **Cost.** Forecasts now take about 1.8 times as much computer time. All 640 forecasts from 8 month-ends of artificial data were made twice with each version, in the order old, new, new, old. Mean computer time rose from 16 to 28 minutes, and the wait from 2.3 to 3.9 minutes on 8 processes. Every forecast's centre was the same in both versions, because these figures hold no case of the fault.
- **The whole run was repeated** on commit `fbfd543`, before any real forecast was made with these models.

### Do these intervals hold as often as they claim?

**With 500 figures, yes. With the shortest real histories, not always.** Each row holds 5,000 draws. The approved limits apply to 500 figures only. The shorter samples were only to be reported.

| Figures | Steps ahead | Case | 80% interval | 95% interval |
|---|---|---|---|---|
| 500 | 5 | Prices, airline | 80.4% | 95.6% |
| 500 | 5 | Prices, AR | 80.6% | 95.4% |
| 500 | 2 | GDP, AR | 79.3% | 95.1% |
| 500 | 2 | GDP, ARMA | 80.3% | 94.9% |
| 500 | 7 | Unemployment, AR | 79.2% | 95.2% |
| 500 | 7 | Unemployment, damped trend | 79.2% | 95.3% |
| 229 | 5 | Prices, airline | 79.7% | 95.2% |
| 229 | 14 | Prices, airline | 78.6% | 94.4% |
| 229 | 5 | Prices, AR | 78.6% | 95.4% |
| 229 | 14 | Prices, AR | 78.5% | **94.0%** |
| 176 | 5 | GDP, AR | 79.4% | 95.5% |
| 176 | 5 | GDP, ARMA | 79.0% | 94.9% |
| 179 | 2 | GDP, AR | 80.3% | **96.2%** |
| 179 | 2 | GDP, ARMA | 79.7% | 95.5% |
| 147 | 7 | Unemployment, AR | 79.6% | 94.9% |
| 147 | 7 | Unemployment, damped trend | **77.6%** | 94.6% |
| 138 | 16 | Unemployment, AR | 79.3% | 94.9% |
| 138 | 16 | Unemployment, damped trend | **75.6%** | **91.9%** |

- **Bold** is outside 78% to 82%, or 94% to 96%. The 94.0% is 93.96% before rounding.
- **Intervals from the damped trend are too narrow on short histories,** most of all a year ahead: 95% intervals held 91.9%. This affects the earliest UK unemployment forecasts, and will be stated beside any result that uses them.
- **A faster program made these draws, not the package itself.** The package would need about 60 hours of computer time for the airline model alone. The faster program uses the same models and likelihood formulas, but its own way of searching. On 120 other series both were run, and the same intervals held the truth in all 120.
- **So coverage does not test the correction above.** It gave the same counts in the second and third runs, as it should, because that program and its way of searching did not change. The evidence for the correction is in criteria 5, 8, 12 and 17.
- The simulated economies are simple. Real ones change, so real coverage may be worse.

## 7. Known limits

- **Two checks are not repeatable from this repository:** criteria 10 and 11 were done once, outside the program. `macrotelos data verify` repeats the other comparisons. For the US it covers only recent years, because the public interface without a key is limited.
- **UK consumer prices before 31 March 2007 are assumed, not observed.** They come from a later edition, cut back by a typical publication delay. The program refuses them unless asked, and then labels them `assumed_release`.
- **OECD editions are dated to the month,** so the exact day a past figure appeared is unknown.
- **"First estimate" means first in an OECD monthly edition,** not the first national release.
- **Ownership.** OECD asks users to check whether others own any of its data. The ownership fields for this dataset are empty, which is not proof. See [DATA_SOURCES.md](DATA_SOURCES.md), section 3.

## 8. Run the checks yourself

```bash
uv run pytest                      # no network, synthetic data
```

```bash
uv run pytest -m realdata          # after downloading the data
```

```bash
uv run macrotelos data verify      # compares with the national sources
```

```bash
uv run python -m validation.run    # section 6 in full, artificial data, several hours
```

Figures about the data on this page come from OECD (2026), "Short-term economic statistics revisions", OECD Data Explorer, https://data-explorer.oecd.org (accessed on 20 December 2026), and from the other sources in [DATA_LICENSES.md](../DATA_LICENSES.md). UK figures from ONS: Source: Office for National Statistics licensed under the Open Government Licence v.3.0.
