# Related work

Reviewed on 20 December 2026. This page records what already exists in the open, so that MacroTelos does not repeat it, and says where a small project can add something.

**[L]** means we called the service or read the repository on that date. **[P]** means we read the project's own page. **[S]** means a secondary source. Where a page says nothing about a feature, we say "not found". That is not proof that the feature does not exist.

## 1. Conclusions

1. **Historical versions of economic data are not new.** ALFRED has offered them for US data for years. MacroTrace stores them locally with an `as_of()` call [L].
2. **The gap we found is a public record of forecast accuracy.** None of the open projects below publishes how accurate its macroeconomic forecasts were on the data available at the time, against a simple benchmark, with uncertainty.
3. **Data licences shape the research.** FRED's terms restrict storage and machine learning, and several open tools are built on FRED ([DATA_SOURCES.md](DATA_SOURCES.md)).

MacroTelos aims to fill the gap in point 2. **It has not done so yet:** only the data engine is built.

## 2. Data services

| Service | What it offers | Limits for this project |
|---|---|---|
| **FRED and ALFRED** | The usual source for US data. ALFRED gives past versions through `realtime_start` and `realtime_end` [P] | Returns today's revised figures unless asked otherwise [P]. The legal terms restrict storage and machine learning [P] |
| **DBnomics** | One interface to many statistical agencies | Returned an error on all three of our calls [L]. Its Python client is under the AGPL [L] |

## 3. Open-source projects

| Project | Licence | What it does | How MacroTelos differs |
|---|---|---|---|
| [MacroTrace](https://github.com/john-ramsey/macrotrace) | GPL-3.0 or later [L] | **The closest earlier work on the data side.** Stores versions from FRED, ONS, the Philadelphia Fed and the World Bank, with `as_of()` [L] | Uses OECD's monthly editions, checks each series against its national source, and plans forecast evaluation |
| [OpenBB](https://github.com/openbq-org/OpenBB) | Apache-2.0 [P] | Connects to many data sources, with econometrics extensions [P] | Its FRED reader drops the version dates [L]. No forecasting extension was found [P] |
| [Fincept Terminal](https://github.com/Fincept-Corporation/FinceptTerminal) | AGPL-3.0 [L] | Desktop program with many data connectors [L] | Past versions of data were not found in the open edition's description [L] |
| [Vintage](https://github.com/RezaSoleymanifar/vintage) | MIT [L] | Point-in-time research that counts how many variants were tried [L] | Built around share prices, not macroeconomic forecasts |
| [ECB Nowcasting Toolbox](https://github.com/baptiste-meunier/Nowcasting_toolbox) | None detected [L] | Dynamic factor models, large Bayesian VARs and bridge equations [L]. Described in [ECB Working Paper 3004](https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp3004~3ce9d0d8ca.en.pdf) | A modelling toolbox, not a data archive. Without a licence its code cannot be reused |
| [New York Fed nowcasting code](https://github.com/FRBNY-TimeSeriesAnalysis/Nowcasting) | BSD-3-Clause [L] | A reference dynamic factor model | Last changed in 2019 [L] |
| [DSGE.jl](https://github.com/FRBNY-DSGE/DSGE.jl) | BSD-3-Clause [L] | The New York Fed's structural model, in Julia | Structural models are out of scope here |
| [macrosynergy](https://github.com/macrosynergy/macrosynergy) | BSD-3-Clause [L] | Point-in-time research tools for trading signals | Designed around a data product that is not open |
| [econforecasting-r](https://github.com/bongohead/econforecasting-r) | None detected [L] | ALFRED versions, nowcasts and backtests in R [S] | Last changed in 2023 [L] |

The list is not complete. It covers what targeted searches found.

## 4. Where MacroTelos is weak

- **Few series.** Six are loaded now. That is deliberate, but it limits what can be studied.
- **The parts are not new.** Version storage, backtesting and scoring all exist elsewhere. The contribution would be doing them together, in the open, with careful data checks.
- **Results may be unexciting.** Simple benchmarks are hard to beat, so many comparisons may end in "not distinguishable".
- **A forecast record grows slowly.** It would gain four GDP outcomes a year for each country.
- **Central banks and survey projects publish records of their own forecasts.** We have not reviewed them.
- **Usefulness is unproven.** No readers have been interviewed.

The academic literature behind the methods is listed in [ECONOMIC_METHODOLOGY.md](ECONOMIC_METHODOLOGY.md), section 14.
