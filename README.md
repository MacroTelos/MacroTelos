# MacroTelos

**How accurately can statistical and machine learning models forecast macroeconomic indicators using only the information available at the time of prediction?**

MacroTelos is an open-source macroeconomic intelligence engine for historical economic data, econometric research and predictive modelling. It is an independent research project that sets out to answer the question above carefully and in the open.

> **Status: early development.** The data engine works. The program can also make and store forecasts, with simple benchmarks and four standard statistical models. It **cannot score them yet**, so there are no accuracy results, and nobody can say which model is better. Machine learning is planned and **not built**.

## What works today, and what is planned

| Capability | State |
|---|---|
| Monthly editions of US and UK GDP, consumer prices and unemployment since 1999 (UK consumer prices since March 2007) | **Works now** |
| Look up a series exactly as it was known on a past date | **Works now** |
| 14 validation rules, and comparison with national sources | **Works now** |
| Revision statistics, charts and a data quality report | **Works now** |
| Simple benchmark forecasts for any past month since 2004, with 50%, 80% and 95% intervals, kept in a store that the program only adds to | **Works now**, in the current code but not in release 0.1.0 |
| Four standard statistical models: autoregression, ARMA, seasonal ARIMA and damped-trend smoothing. Estimates that need a search are checked, and refused if a better one is found. That does not prove an estimate is the best possible | **Works now**, in the current code but not in release 0.1.0. Tested on artificial data |
| Scoring all of these forecasts, with significance tests | Planned next |
| Forecasts published before the outcome is known | Planned |
| Interactive dashboard | Planned |
| Machine learning models | Planned, after the simple models |

For UK consumer prices before March 2007, the program can only estimate what was known. It does so only when asked, and labels the result.

## Why this question is harder than it looks

Economic figures change after they are published. In July 2012, the published figures said the UK economy had shrunk for two quarters in a row. Today's figures say it grew in both:

| UK GDP growth on the previous quarter | As published in July 2012 | As published in December 2026 |
|---|---|---|
| October to December 2011 | −0.36% | +0.07% |
| January to March 2012 | −0.33% | +1.06% |

Many forecasting tests use today's corrected figures. That gives the model information nobody had at the time, and makes it look better than it was. MacroTelos is being built to test each model on the data exactly as it stood on each past date. The data part is done, and the first forecasts can be made. Scoring them comes next.

## Try it

You need Git and [uv](https://docs.astral.sh/uv/), which installs Python for you.

```bash
git clone https://github.com/MacroTelos/MacroTelos.git
```

```bash
cd MacroTelos
```

```bash
uv sync --locked
```

Download the real data. This makes three requests to OECD and takes about 20 seconds:

```bash
uv run macrotelos data fetch oecd
```

UK consumer prices from June 2018 come from the Office for National Statistics (ONS). ONS asks automated tools to name a web page that describes their use, without your name, username or email in its address. Put yours in place of the example. This takes about five minutes, because it asks for one file at a time:

```bash
MACROTELOS_CONTACT_URL=https://example.org/my-project uv run macrotelos data fetch ons
```

Ask what was known on a past date:

```bash
uv run macrotelos data show GBR.gdp --as-of 2012-07-31 --last 2
```

```text
GBR.gdp as known on 2012-07-31
  vintage     ed:201207 of oecd.stes_rev.GBR.Q.B1GQ_Q
  known from  2012-07-31 23:59 UTC
  measures    GBR.GDP (quarterly)
  evidence    vintage
  credit      OECD (2026), "Short-term economic statistics revisions", OECD Data Explorer, https://data-explorer.oecd.org

               value  quarterly %
2011Q4  3.595000e+11        -0.36
2012Q1  3.583000e+11        -0.33
```

Draw the charts below from your own copy:

```bash
uv run macrotelos data charts docs/figures
```

Targets are `GBR.gdp`, `USA.gdp`, `USA.cpi`, `GBR.unemployment`, `USA.unemployment` and `GBR.cpi`. Other commands are `status`, `report`, `verify` and `rebuild`. To try everything without downloading, use made-up data: run `uv run macrotelos data demo`, then add `--demo` to the other commands.

### Make forecasts from the past

This makes every benchmark forecast for one date, using only what was known then, and stores it:

```bash
uv run macrotelos forecast make --from 2019-06 --to 2019-06 --benchmarks-only
```

Leave out `--benchmarks-only` to include the four statistical models. That takes a few minutes for each date, because each model estimates again at every earlier month. For many dates, add `--workers 8` to use 8 processes.

```bash
uv run macrotelos forecast show GBR.gdp --made 2019-06
```

This lists how many forecasts could be compared with an outcome, and why the others could not. It does not say how good they were:

```bash
uv run macrotelos forecast scoreable --reasons
```

These are **not** predictions made in advance. They are made today from old data, and labelled that way.

## First results from real data

These describe published statistics. They are not forecasts.

![Quarterly real GDP growth in the US and UK since 2000](docs/figures/gdp-growth.png)

![Twelve-month consumer price inflation in the US and UK since 2000](docs/figures/inflation.png)

![Unemployment rates in the US and UK since 2000](docs/figures/unemployment.png)

| Latest figure known on 20 December 2026 | United States | United Kingdom |
|---|---|---|
| GDP growth on the previous quarter, July to September 2026 | 1.05% | 0.74% |
| Consumer prices, change over 12 months | 3.7% (September) | 3.6% (November) |
| Unemployment rate | 4.0% (November) | 4.6% (three months centred on August) |

**First estimates of GDP growth move a lot.** For the UK in 2005 to 2019, the average revision was about as large as the average first estimate:

![First and latest estimates of GDP growth, 2005 to 2019](docs/figures/gdp-revisions.png)

| Quarterly GDP growth | Quarters | Average first estimate | Average size of revision | Largest | Changed sign |
|---|---|---|---|---|---|
| UK, 2005–2019 | 60 | 0.30% | 0.29 points | 1.26 | 6 |
| US, 2005–2019 | 60 | 0.49% | 0.30 points | 1.22 | 5 |
| UK, 2022–2025 | 16 | 0.19% | 0.17 points | 0.64 | 3 |
| US, 2022–2025 | 16 | 0.50% | 0.15 points | 0.56 | 2 |

"First" means first in an OECD monthly edition. Revisions include changes of method, and recent quarters are still being revised.

Sources: OECD (2026), "Short-term economic statistics revisions", OECD Data Explorer, https://data-explorer.oecd.org (accessed on 20 December 2026). UK consumer prices from June 2018: Office for National Statistics licensed under the Open Government Licence v.3.0. Anyone sharing these charts or tables must show these credits and pass on OECD's condition that others do the same.

## Can the data be trusted?

| Check on real data, 2026-12-20 | Result |
|---|---|
| Loaded from OECD | 335 monthly editions of each of 6 series, 1999 to 2026: 901,946 figures and 24 gaps |
| Loaded from the UK Office for National Statistics (ONS) | 135 versions of the consumer price index, 2015 to 2026: 54,002 figures |
| Compared with the downloaded files by a separate program | No differences |
| Rebuilt from the saved files | Identical |
| US GDP growth against the US Bureau of Economic Analysis | Identical in all 266 quarters since 1960 |
| US unemployment against the US Bureau of Labor Statistics | Identical in all 802 months since 1960 |
| US inflation against the same | Within 0.07 points in all 788 months |
| UK GDP growth against ONS | Within 0.05 points in all 265 quarters |
| **Past** UK GDP growth, all 335 OECD editions, against ONS's own record of what it had published by then | Within 0.1 points in each edition's latest 40 quarters. The 85 first estimates since 2005 are within 0.04 |
| UK unemployment against ONS | Identical from April 1992. **Earlier years differ by up to 1.2 points, so they are not used** |
| Warnings raised | 60, all listed in the [data quality report](docs/DATA_QUALITY.md) |

Sources for these comparisons: U.S. Bureau of Economic Analysis; U.S. Bureau of Labor Statistics; Office for National Statistics licensed under the Open Government Licence v.3.0; and OECD, credited above.

The comparison with the US Bureau of Economic Analysis, and the one of past UK editions, were one-off checks made outside the program. `uv run macrotelos data verify` repeats the others, though for the US it covers only recent years.

| Check on the software | Result |
|---|---|
| Automated tests | 340 passed, with the network blocked. 21 more pass on the real data |
| Random histories compared with a plain definition of `as_of` | 1,000, no differences |
| Random histories in which later figures were changed | 1,000, no forecast changed |
| Test coverage | 98% |
| Deliberate bugs planted in the data code | 15 of 15 caught |
| Deliberate bugs planted in the forecasting code | 23 of 24 caught. The other now has a test |
| Acceptance criteria for the data engine | **23 of 23 met** |
| Acceptance criteria for the forecasting foundations | **12 of 12 met.** Forecasts agree within 2e-15 on Linux, an Apple-chip Mac and an Intel Mac |

[Validation](docs/VALIDATION.md) lists the rules, the evidence for each criterion and the known limits.

## How it works

| Part | What it does |
|---|---|
| Licence check | Refuses to download or store a source until a named person has signed its policy file |
| Raw archive | Saves each response unchanged, with a fingerprint, before anything reads it |
| Readers | OECD and ONS files. US Bureau of Labor Statistics files are used for checks only |
| Validation | 14 rules. They look for missing months, changes of definition, unit or base year, and rewritten history |
| Store | Adds new versions and never overwrites old ones. It can be rebuilt exactly from the raw files |
| `as_of` | Returns one whole version of a series as known at the end of a given day, with its source credit. Refuses if the right source is not loaded |
| Forecasts | Hands each model plain figures only, so it cannot look anything up. Stores each forecast with the edition and code it came from |
| Outcomes | Finds the figure a forecast should be compared with, or says why there is none. Models cannot reach this part |

## What is planned

1. **Score the simple rules,** such as "no change from last month", under settings published first.
2. **Compare the four statistical models with them,** on the same dates.
3. **Show uncertainty,** and check whether the stated uncertainty was honest.
4. **Publish forecasts in advance,** then score all of them, good or bad.
5. **Add machine learning models** only then, scored in exactly the same way as the simple ones.

The order is in the [roadmap](docs/DEVELOPMENT_ROADMAP.md).

## Two kinds of evidence

| | What it means | How much it proves |
|---|---|---|
| **Pseudo-real-time backtest** | A test on the past, using data as published at the time | Useful, but we already know what happened when we choose the models |
| **Prospective forecast** | A forecast published before the outcome is known | The strongest evidence, but it builds up slowly |

These will always be labelled and never mixed.

## What we have learned so far

These come from checking the data. They are not forecasting results.

- **Labels can mislead.** One international series called "CPI All items" for the UK turned out to be three different price indices at different times. Used without checking, it would have produced false forecast errors.
- **Missing data can be silent.** US consumer prices for October 2025 were never collected. One source simply leaves the month out, with no warning.
- **Old history can be spliced.** OECD's UK unemployment rate matches the national figures exactly from April 1992, but not before.
- **Small improvements are hard to prove.** With 60 quarters of data, a model that is truly 10% more accurate would be detected only about one time in three. Expect many results to read "not distinguishable".

The evidence is in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) and [docs/ECONOMIC_METHODOLOGY.md](docs/ECONOMIC_METHODOLOGY.md).

## Documents

| Document | Read it for |
|---|---|
| [Validation](docs/VALIDATION.md) | How the data and the forecasting code are checked, with the evidence and its limits |
| [Validation report](validation/REPORT.md) | The full test run of the statistical models on artificial data, with every setting and seed |
| [Data quality report](docs/DATA_QUALITY.md) | Every warning raised on the real data |
| [Data sources](docs/DATA_SOURCES.md) | Where the data comes from, its problems and its terms |
| [Economic methodology](docs/ECONOMIC_METHODOLOGY.md) | How forecasts are made, the models and how they are estimated, the planned tests, and 12 corrections made to the design |
| [Architecture](docs/ARCHITECTURE.md) | How the software is organised, and what is missing |
| [Roadmap](docs/DEVELOPMENT_ROADMAP.md) | What comes next |
| [Related work](docs/RELATED_WORK.md) | What already exists |

## Limits

- **It does not measure accuracy yet,** so nobody can say how good its forecasts are.
- **Some early intervals are too narrow.** The worst case is UK unemployment a year ahead, at the earliest dates. [Validation](docs/VALIDATION.md#5-forecasting-foundations) gives the figures.
- Only the US and UK are covered.
- It is not investment advice, and it will not produce trading signals.
- A good past record does not guarantee a good future one.
- It measures how well models *predict*. It does not show what *causes* economic change.
- It is a research project, not a service. There are no guarantees of support or uptime.

## How it is made

MacroTelos is developed with AI-assisted software engineering. Claude, an AI model made by Anthropic, wrote most of the code and documentation under the direction of the project's owner, who sets the research question, reviews the data licences and approves each stage. Commits written with Claude name it as a co-author.

AI is not a source of data or results here. Every figure comes from a named publisher and can be reproduced with the commands above, apart from the one-off checks marked as such. Language models do not make forecasts in this project.

## Cite

Use the **Cite this repository** button on GitHub, or [CITATION.cff](CITATION.cff). Please credit the data publishers as well.

## Contact and automated downloads

This is a research project, not a company. Its software downloads public statistics from OECD, ONS and the US Bureau of Labor Statistics, in small numbers and well below their published limits. If it causes a problem, or you have a question, please [open an issue](https://github.com/MacroTelos/MacroTelos/issues).

## Licence and data

Original source code is released under the [Apache License 2.0](LICENSE). To contribute, see [CONTRIBUTING.md](CONTRIBUTING.md). To report a security problem, see [SECURITY.md](SECURITY.md).

**That licence does not cover the data.** Economic data belongs to its publishers and stays under their terms. This repository contains no downloaded data files. The charts and tables made from OECD and ONS data carry their credit conditions. Credits and terms for each source are in [DATA_LICENSES.md](DATA_LICENSES.md). MacroTelos is not affiliated with or endorsed by any of them.
