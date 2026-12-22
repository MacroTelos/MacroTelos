# Validation

This page says how MacroTelos decides that its data and its forecasting code can be trusted, and shows the evidence. Sections 1 to 4 cover the data. Section 5 covers how forecasts are made and stored. **Nothing here is about forecast accuracy,** which has not been measured.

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
| 179 quarters | 2 | GDP, rolling mean | 78.5%, 94.8% | 81.0%, 95.1% |
| 176 quarters | 5 | GDP, rolling mean | 79.1%, 94.9% | 79.5%, 94.3% |
| 229 months | 5 | Prices, base effect | 78.2%, 94.7% | 79.2%, 94.2% |
| 229 months | 14 | Prices, base effect | 78.8%, 94.8% | **77.5%, 93.6%** |
| 147 months | 7 | Unemployment, no change | 78.2%, 94.2% | **77.7%, 93.6%** |
| 138 months | 16 | Unemployment, no change | **75.3%, 91.1%** | **74.1%, 90.5%** |
| 149 months | 17 | Unemployment, no change | **75.8%, 91.5%** | **75.9%, 91.1%** |

- **Bold** is outside the limits in criterion 7. The figure of 93.9% was checked with 30,000 new draws, which gave about 94.5%.
- The shorter samples are the shortest real ones behind any forecast of 2005 to 2019, for that number of steps: GDP from 1960, UK prices from 1988 and UK unemployment from 1992.
- **Corrected on 21 December 2026.** The first version of this table used 180 quarters and 152 months, which are not the shortest samples in use. It was measured again at the true lengths. The worst case is worse than first reported.
- **So the earliest UK unemployment intervals, a year ahead, are too narrow.** This will be stated beside any result that uses them.
- The simulated economies are simple. Real ones change, so real coverage may be worse.

## 6. Known limits

- **Two checks are not repeatable from this repository:** criteria 10 and 11 were done once, outside the program. `macrotelos data verify` repeats the other comparisons. For the US it covers only recent years, because the public interface without a key is limited.
- **UK consumer prices before 31 March 2007 are assumed, not observed.** They come from a later edition, cut back by a typical publication delay. The program refuses them unless asked, and then labels them `assumed_release`.
- **OECD editions are dated to the month,** so the exact day a past figure appeared is unknown.
- **"First estimate" means first in an OECD monthly edition,** not the first national release.
- **Ownership.** OECD asks users to check whether others own any of its data. The ownership fields for this dataset are empty, which is not proof. See [DATA_SOURCES.md](DATA_SOURCES.md), section 3.

## 7. Run the checks yourself

```bash
uv run pytest                      # no network, synthetic data
```

```bash
uv run pytest -m realdata          # after downloading the data
```

```bash
uv run macrotelos data verify      # compares with the national sources
```

Figures about the data on this page come from OECD (2026), "Short-term economic statistics revisions", OECD Data Explorer, https://data-explorer.oecd.org (accessed on 20 December 2026), and from the other sources in [DATA_LICENSES.md](../DATA_LICENSES.md). UK figures from ONS: Source: Office for National Statistics licensed under the Open Government Licence v.3.0.
