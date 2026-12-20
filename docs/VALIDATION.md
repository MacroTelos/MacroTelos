# Validation

This page says how MacroTelos decides that its data can be trusted, and shows the evidence. It covers the **data engine only**. No forecasting model exists yet, so nothing here is about forecast accuracy.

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

## 5. Known limits

- **Two checks are not repeatable from this repository:** criteria 10 and 11 were done once, outside the program. `macrotelos data verify` repeats the other comparisons. For the US it covers only recent years, because the public interface without a key is limited.
- **UK consumer prices before 31 March 2007 are assumed, not observed.** They come from a later edition, cut back by a typical publication delay. The program refuses them unless asked, and then labels them `assumed_release`.
- **OECD editions are dated to the month,** so the exact day a past figure appeared is unknown.
- **"First estimate" means first in an OECD monthly edition,** not the first national release.
- **Ownership.** OECD asks users to check whether others own any of its data. The ownership fields for this dataset are empty, which is not proof. See [DATA_SOURCES.md](DATA_SOURCES.md), section 3.

## 6. Run the checks yourself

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
