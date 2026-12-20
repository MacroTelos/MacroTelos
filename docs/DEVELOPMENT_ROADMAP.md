# Development roadmap

Only the data engine exists today. Everything after phase 1 is a plan and may change.

| Phase | Result | Release | State |
|---|---|---|---|
| 1 | **Data engine:** past editions of US and UK GDP, consumer prices and unemployment, with validation | v0.1.0 | Built |
| 2 | **Backtester:** simple benchmark models, scoring and significance tests | | Planned |
| 3 | **First forecasts:** simple models, a scorecard, and forecasts published before the outcome | v0.2 | Planned |
| 4 | **Dashboard:** forecasts, errors and data vintages in a browser | v0.3 | Planned |
| 5 | **Machine learning:** elastic net, random forest and boosted trees, scored exactly like the simple models | v0.4 | Planned |
| 6 | Monetary policy rules | v0.5 | Idea |
| 7 | Euro area and country comparison | v0.6 | Idea |
| 8 | AI research assistant that explains results and never forecasts | v0.7 | Idea |

Phases 1 to 5 answer the main research question. Phases 6 to 8 are extensions, and each needs a fresh decision.

## Rules

- A phase starts only when the one before it meets **all** its acceptance criteria. Those for phase 1 are in [VALIDATION.md](VALIDATION.md).
- Criteria test whether the work is *correct*, never whether a model performs well.
- Simple models come before complex ones.
- Experiment settings are published before results are seen. Poor results are published too.
- There are no dates, because progress depends on the time available.

## Before forecasting starts

The [methodology](ECONOMIC_METHODOLOGY.md) lists known problems in the forecasting design, in section 13. They must be fixed before any backtest is run.

## Out of scope

Trading signals, investment advice, real-time market data, large structural (DSGE) models, commercial features, and forecasts made by language models.
