# Architecture

MacroTelos is **one Python package**, a local DuckDB file and a command-line interface. It runs on a laptop with no server.

> **What exists today is the data engine, and forecasts from benchmarks and four standard statistical models** (sections 1 to 4). Nothing scores them yet. Section 5 describes planned parts. They are designs, not features.

## 1. How data flows

```mermaid
flowchart TD
    S[OECD and ONS] --> D[Download, if the licence policy is signed]
    D --> R[(Raw files, hashed)]
    R --> K[Parse and validate]
    K --> V[(DuckDB vintages)]
    V --> I[InformationSet as_of t]
    I --> O[Command line, charts and quality report]
    I --> M[Models: plain figures in, forecast out]
    E[Econometrics: estimate, or refuse] --- M
    M --> F[(Stored forecasts, add only)]
    V --> Y[Outcome book]
    F --> C[List of what can be scored]
    Y --> C
    C -.-> P[Planned: scores, results page and dashboard]
```

The key boundary is `InformationSet`. Nothing that reads from it can see data published after the chosen date. Outcomes take a separate path, which models and the code that stores forecasts cannot import.

```python
class InformationSet:
    as_of: datetime

    def series(self, target: str) -> SeriesView: ...  # one whole vintage
    def manifest(self) -> dict[str, Any]: ...  # exactly what was used
```

- It copies its data when it is built and keeps no link to the store, so a model cannot ask for more.
- Callers ask for a target such as `GBR.cpi`. The catalogue decides which series supplies it on each date, and refuses to mix definitions.
- Only `download.py` uses the network. Connectors turn bytes into records, so parsing can be repeated from stored files.
- Validation runs before anything is stored. A failed rule writes nothing and explains why. The rules are in [VALIDATION.md](VALIDATION.md).
- Loading the same response twice changes nothing.

**Forecasts.**

- A model receives a `Sample`: figures, their first date and their unit. It is a sealed copy, with no link back to the data.
- `engine.py` checks each edition's date again, works out the steps ahead and asks each model once for all horizons. The answer holds a forecast from every earlier position in the edition, which gives the past errors.
- A `Forecast` is one row with everything needed to repeat it: edition, sample, data hash, model version and settings, code hash, interval and source credit. If it could not be made, the row holds the reason.
- A model that estimates also stores what happened: its parameters, any retry, the library versions, and the exact past dates that failed or used earlier parameters. Files written before these columns existed still open, and their fingerprints still match.
- Forecast dates are independent of each other. `forecast make --workers 8` spreads them over 8 processes, and the number of processes cannot change a figure. `--benchmarks-only` leaves out the models that estimate, which take far longer.
- `ForecastStore` can add and read. It has no way to change or delete. Making the same forecast again changes nothing. A different one for the same place is refused.
- **Limit.** The store is a local file, so its owner could still edit it with other tools. Each row has a fingerprint that shows accidental changes, not deliberate ones. This is why a locally stored forecast never counts as made in advance.

## 2. Repository structure

```text
MacroTelos/
├── README.md, CONTRIBUTING.md, SECURITY.md, CITATION.cff
├── LICENSE, NOTICE            # Apache-2.0, source code only
├── DATA_LICENSES.md           # credits and terms for each data source
├── pyproject.toml, uv.lock
├── .github/workflows/
│   ├── ci.yml                 # every push to main and every pull request
│   └── contract.yml           # weekly, live sources
├── docs/                      # methodology, sources, validation, design
├── policies/                  # one signed licence policy per source
├── catalogue/series.yaml      # series, definitions, expected changes, targets
├── src/macrotelos/
│   ├── cli.py
│   ├── core/                  # errors, periods, configuration
│   ├── econometrics/          # arrays in, numbers out: no file, network or clock
│   │   ├── likelihoods.py     # our own exact likelihoods and forecasts
│   │   ├── search.py          # climbs to the top of the nearest hill
│   │   ├── estimation.py      # the declared procedure, and its check
│   │   ├── autoregression.py, arma.py, airline.py, damped_trend.py
│   │   └── diagnostics.py     # residual test and forecast variances
│   ├── forecasting/
│   │   ├── origins.py         # forecast dates, horizons and steps
│   │   ├── sample.py          # what a model is given, and units
│   │   ├── distributions.py   # Student-t intervals
│   │   ├── models.py          # what a model is, and its past errors
│   │   ├── benchmarks.py      # rolling mean, mean, no change, base effect
│   │   ├── estimated.py       # the four models that estimate something
│   │   ├── engine.py          # makes every forecast for one date
│   │   ├── records.py         # stored forecasts, add only
│   │   ├── outcomes.py        # four definitions of the truth
│   │   └── scoreable.py       # what can be scored, and why not
│   └── data/
│       ├── licence.py         # reads and enforces policies
│       ├── catalogue.py       # reads and checks the catalogue
│       ├── download.py        # the only code that uses the network
│       ├── raw.py             # raw file archive
│       ├── records.py         # what a vintage and a check result are
│       ├── connectors/        # oecd.py, ons.py, bls.py
│       ├── validate.py        # validation rules
│       ├── store.py           # DuckDB, append only
│       ├── information.py     # InformationSet, as_of
│       ├── pipeline.py        # fetch, check, store, rebuild, verify
│       ├── revisions.py       # first estimate against the latest one
│       ├── charts.py, report.py
│       └── synthetic.py, demo.py
├── validation/                # the full validation run, on artificial data
│   ├── run.py, report.py      # every part, then REPORT.md
│   ├── reference.py, judge.py # a separate search, and the comparison with it
│   ├── close.py               # series whose likelihood has two hills close together
│   ├── coverage.py, fast.py   # do the intervals hold as often as they claim?
│   ├── histories.py, lags.py  # no look-ahead, and the lag that BIC chooses
│   ├── series.py              # the artificial series
│   └── planted.py, faults.py  # wrong estimates, and faults put into the code
└── tests/
    ├── unit/, econometrics/, property/, leakage/, reproduction/, statistical/
    ├── realdata/              # needs downloaded data
    └── contract/              # needs the network
```

Downloaded data goes to a local `data/` folder that Git ignores.

The automated checks enforce seven import rules:

1. The command line sits on top of `forecasting`, then `data` and `econometrics` side by side, then `core`.
2. `data.information`, which answers "what was known", cannot import anything that downloads.
3. Connectors cannot import the store, the downloader or the pipeline.
4. Models cannot import the data package, the stored forecasts or the outcomes.
5. The code that makes and stores forecasts cannot import a downloader or the outcomes.
6. Only `econometrics` imports `statsmodels`.
7. `econometrics` cannot import anything that reads files, databases or the network.

## 3. Technology

| Area | Choice | Reason |
|---|---|---|
| Language | Python 3.12 or newer | Needed by current scientific packages |
| Environment | `uv` with a committed lockfile | Exact, repeatable installs |
| Storage | DuckDB | Analytical SQL in one local file |
| Data frames | pandas | Shared with `statsmodels` |
| Estimation | `statsmodels`, held to version 0.15 | Well-known estimators. Its answers are a starting point, and are always checked |
| Arithmetic | NumPy and SciPy | Arrays, and the Student-t distribution |
| Validation of settings | Pydantic | Checks the policy and catalogue files |
| Downloads | `httpx` | Can be tested without a network |
| Command line | Typer | Typed commands |
| Charts | Matplotlib | Static and repeatable |
| Quality | Ruff, mypy, pytest, Hypothesis, import-linter, pip-audit | Style, types, tests, import rules, known vulnerabilities |

**Deliberately left out:** separate services, message queues, a database server, a scheduler, user accounts and hosting. One person on one computer does not need them.

## 4. Safeguards

### Security

| Risk | What is in place |
|---|---|
| Keys or contact details committed to Git | No key is needed. `.env` and `data/` are ignored by Git. There is **no automatic secret scan** in the checks; scans are run by hand before a release |
| Keys or contact details in stored requests | Logins and any query value that looks like a credential or contact are removed before saving. A test covers this |
| Contact details sent to ONS | Each user sets their own web page in `MACROTELOS_CONTACT_URL`. The program never supplies or guesses one, and refuses an email address |
| Broken or malicious responses | Strict parsing. Settings files are read with the safe YAML loader, and nothing downloaded is executed. There is **no limit on download size** |
| Vulnerable packages | The lockfile pins exact versions and hashes. `pip-audit` runs in the checks. Updates are made by hand |
| Pull requests from forks | The checks run with read-only permission and use no secrets. The tests block network access |

### Reproducibility

- `macrotelos data rebuild` recreates the database from the raw files and compares it with the current one.
- Every vintage keeps the hash of the file it came from.
- Each user downloads their own copy. If a publisher rewrites a past edition, the hash shows it.

### Testing

| Layer | Checks | Runs |
|---|---|---|
| Unit | Parsing, storage and commands. Each rule accepts good data and rejects a planted fault | Every push to main and pull request |
| Property | `as_of` never returns later data, and later data never changes a forecast, over generated histories | Every push to main and pull request |
| Leakage | Planted future values and other faults are stopped | Every push to main and pull request |
| Reproduction | Rebuilding gives identical tables. Forecasts match a reference file on every type of computer | Every push to main and pull request |
| Econometrics | Every estimate against a separate reference. Planted wrong estimates are caught | Every push to main and pull request |
| Statistical | Intervals hold as often as they claim, on artificial data | Every push to main and pull request. The slower models are in the full run |
| Full validation run | Thousands of artificial series, 1,000 histories and 16 planted faults. It writes a report | By hand, before a model is released or changed |
| Real data | The downloaded data meets the criteria in [VALIDATION.md](VALIDATION.md) | By hand, after a download |
| Contract | Live sources still have the expected form | Weekly. A failure shows on the Actions page |

The weekly check skips ONS unless a contact page is set in the repository's settings. OECD may also refuse requests from a shared cloud address. That is reported separately from a change in the data.

## 5. Planned parts

None of this is built. The order and release numbers are in the [roadmap](DEVELOPMENT_ROADMAP.md).

| Part | Design intention |
|---|---|
| Significance tests | Pure functions: arrays in, results out. No storage, network or clock |
| Scoring | Reads stored forecasts, never models. Runs only from a committed experiment file |
| Results | Each result carries a manifest: data vintages and hashes, code version, settings, random seed, and whether it is a backtest or a prospective forecast |
| Machine learning | The same interface and scoring as the simple models, so they cannot get different data |
| Dashboard | Reads stored results only. It fits no models and downloads nothing |
| Policy rules and country comparison | Refuse comparisons between incompatible definitions |
| AI research assistant | An idea, not a commitment. It would explain stored results and never forecast |

## 6. Design decisions

| Decision | Alternative | Would change if |
|---|---|---|
| OECD revisions database as the main source | FRED and ALFRED | Written permission from FRED arrives, as an addition |
| One package | Several services | Several people need to write at once |
| DuckDB | SQLite, Postgres | Several people need to write at once |
| Store whole vintages | Store only the changes | Size becomes a real problem |
| Forecasts in their own database file | The same file as the data | Never, while rebuilding the data must not touch forecasts |
| UK consumer prices from OECD editions of March 2007 to May 2018, then ONS | One source only | A better archive of past versions is found |
| Check every library estimate, and search again if a better one is found | Trust the optimiser when it gives no warning | Never. Silent failures were common in tests |
| Build a small vintage store | Use MacroTrace, which is under the GPL | The project's licence changes |
