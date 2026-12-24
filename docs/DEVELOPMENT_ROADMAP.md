# Development roadmap

The data engine exists, and so do the first two parts of phase 2. Everything else is a plan and may change.

| Phase | Result | Release | State |
|---|---|---|---|
| 1 | **Data engine:** past editions of US and UK GDP, consumer prices and unemployment, with validation | v0.1.0 | Built |
| 2 | **Forecasting and evaluation:** benchmarks, standard statistical models, scoring and significance tests | v0.2.0 | Started |
| 3 | **Live forecasts:** forecasts published before the outcome, and a scorecard | v0.3 | Planned |
| 4 | **Dashboard:** forecasts, errors and data vintages in a browser | v0.4 | Planned |
| 5 | **Machine learning:** elastic net, random forest and boosted trees, scored exactly like the simple models | v0.5 | Planned |
| 6 | Monetary policy rules | v0.6 | Idea |
| 7 | Euro area and country comparison | v0.7 | Idea |
| 8 | AI research assistant that explains results and never forecasts | v0.8 | Idea |

Phases 1 to 5 answer the main research question. Phases 6 to 8 are extensions, and each needs a fresh decision.

## Phase 2 in steps

| Step | Result | State |
|---|---|---|
| A | **Foundations:** forecast dates, benchmarks with intervals, outcome definitions, stored forecasts | Built. All 12 criteria met |
| B | **Standard models:** autoregression, ARMA, seasonal ARIMA and damped-trend smoothing | Built. Not complete: one criterion is not met, and one waits for GitHub's checks. See [VALIDATION.md](VALIDATION.md), section 6 |
| C | **Scoring:** published experiment files, accuracy, interval coverage and significance tests. Also the same models on today's revised data, to measure how much that misstates accuracy | Planned |
| D | **Structural breaks and event periods** | Planned |
| E | **Models with several series,** only where they can be justified | Planned |
| F | **Results page and release** | Planned |

Each step is reviewed before the next one starts.

## Rules

- A phase starts only when the one before it meets **all** its acceptance criteria. Those for phase 1, and for steps A and B of phase 2, are in [VALIDATION.md](VALIDATION.md).
- Criteria test whether the work is *correct*, never whether a model performs well.
- Simple models come before complex ones.
- Experiment settings are published before results are seen. Poor results are published too.
- There are no dates, because progress depends on the time available.

## Before any accuracy is measured

- The settings must be written in a committed file first.
- The [methodology](ECONOMIC_METHODOLOGY.md), section 13, lists 12 problems found in the first design. All are corrected on paper. Those marked planned must also be built.

## Out of scope

Trading signals, investment advice, real-time market data, large structural (DSGE) models, commercial features, and forecasts made by language models.
