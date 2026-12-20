# Data sources and schema

Checked on 20 December 2026.

Evidence tags: **[L]** live call, **[P]** primary page read, **[PA]** primary page read in full from a dated Internet Archive copy, **[S]** search extract or third party, **[A]** assumption or judgement, **[K]** background knowledge not yet checked.

This is an engineering reading of the published terms, not legal advice. Read the live terms yourself before relying on it.

## 1. Decision

| Source | Role | Why |
|---|---|---|
| **OECD revisions database** | **In use:** main source | Free monthly vintages for 51 areas, no key, permissive data terms |
| **ONS** | **In use:** UK consumer prices from June 2018, and checks | OECD's UK price series changes index twice (section 2). ONS publishes the index itself, with dated versions |
| **Official US and UK policy rates** | Planned: policy rules | Official, open, unrevised |
| **ECB** | Planned: euro area | Has real-time inflation vintages the OECD database lacks |
| **World Bank** | Planned: country comparison | 144 archived database versions; annual data only |
| **IMF** | Planned: country comparison | Broad coverage, but few archived forecast editions and stricter terms |
| **FRED / ALFRED** | **Excluded** | Terms conflict with stored data and with machine learning, which is part of our research question |

### The FRED finding

Many macroeconomic tools start with FRED. MacroTelos does not use it.

- The [FRED legal terms](https://fred.stlouisfed.org/legal/terms/) say users may not, without prior written consent, "Store, cache, or archive any portion" of FRED services or content [P].
- They also bar use "in connection with the development or training of any software program or system or machine learning" [P]. This applies to non-commercial, educational and personal use too.
- The separate [API terms page](https://fred.stlouisfed.org/docs/api/terms_of_use.html) does not repeat either clause [P]. The [June 2024 notice](https://fred.stlouisfed.org/news/2024/06/weve-updated-our-terms-of-use-action-requested) applies both to the API [P].

A reproducible research platform must store what it used. Our reading is that FRED cannot be the base without written consent. Most of the underlying US series come from agencies we can use directly.

With written permission, FRED could be added as a cross-check. Nothing in the roadmap depends on it.

## 2. Source evaluation

### Summary

| | FRED | World Bank | IMF | OECD | ECB |
|---|---|---|---|---|---|
| Key needed | Yes [P] | No [L] | No for our calls [L] | No [L] | No [L] |
| Format | JSON, XML | JSON, XML | SDMX 2.1 and 3.0, CSV [L] | SDMX, CSV [L] | SDMX 2.1, CSV [L] |
| Rate limit | 120 requests/min [P] | None published; "reasonable" use [P] | None found [P] | 60 downloads/hour [PA] | Not verified; docs returned 503 |
| Vintages | Yes (ALFRED) [P] | 144 versions, 1989–2026 [L] | Some named vintage datasets [L] | Monthly editions, 1999–2026 [L] | Real Time Database only [L] |
| Storage allowed | No, without consent [P] | Yes, CC BY 4.0 [P] | Implied, not explicit [P] | Yes [PA] | Reuse with attribution [P] |
| Redistribution | Restricted [P] | Yes, with credit [P] | Yes for IMF Data, with conditions [P] | Yes, any purpose, with credit [PA] | Yes, with attribution [P] |
| ML restriction | Yes, broad [P] | None found [P] | LLM training needs permission [P] | None found [PA] | None found [P] |
| Main frequency | All | Annual | Annual to monthly | Monthly, quarterly | Daily to annual |

### OECD

- **Access:** `https://sdmx.oecd.org/public/rest/`, no key. The catalogue holds 1,576 dataflows [L].
- **Key dataset:** `OECD.SDD.STES,DSD_STES_REVISIONS@DF_STES_REVISIONS` (short-term economic statistics revisions). Its `EDITION` dimension is a monthly vintage [L]. OECD's own description says it lets analysts test forecasting models "in simulated real-time" [L].
- **Wider coverage:** 51 areas and 22 measures, including GDP components, production, retail trade, trade, earnings, M3 and leading indicators [L].
- **Gap:** recent euro area (`EA20`) editions have no consumer prices [L].

**Edition history for the six target series.** We downloaded every edition of every series: 901,946 rows, 95 MB of CSV, 3.4 MB compressed, in three requests [L].

| Series | Editions | Missing editions | First observation, March 2005 edition | Notable |
|---|---|---|---|---|
| UK real GDP | 335, Feb 1999–Dec 2026 | 0 | 1960 | July 2013 edition starts in 1997, October 2014 in 1963 |
| US real GDP | 335, Feb 1999–Dec 2026 | 0 | 1960 | August 2009 edition starts in 1995 |
| UK consumer prices | 335, Feb 1999–Dec 2026 | 0 | 1960 | **Changes index twice.** See below |
| US consumer prices | 335, Feb 1999–Dec 2026 | 0 | 1960 | October 2025 missing from 12 editions |
| UK unemployment rate | 335, Feb 1999–Dec 2026 | 0 | 1982 | One edition ends a month earlier than the one before it |
| US unemployment rate | 335, Feb 1999–Dec 2026 | 0 | 1960 | October 2025 missing from 12 editions |

There are no duplicate keys and no empty values. Three status flags appear: `A`, `E` and `B` [L]. From 2005 onward, the short GDP editions all fall outside the quarter-end months, so quarterly forecast origins in March, June, September and December avoid them.

**Are these the series we think they are?** We compared each one with its national source [L].

| OECD series | Compared with | Result |
|---|---|---|
| UK GDP growth, Dec 2026 edition | ONS `IHYQ` | Matches within 0.05 pp over 265 quarters, which is rounding |
| UK unemployment, Dec 2026 edition | ONS `MGSX` | **Identical from April 1992. Before that, 104 of 111 months differ: typically by 0.6 to 1.0 pp in 1983–84, 0.1 pp in 1985–89 and 0.2 to 0.4 pp after that. The largest gap is 1.2 pp.** Older editions are close but not identical, up to 0.5 pp apart |
| US unemployment | BLS `LNS14000000` | Dec 2026 edition identical over 802 months. Within 0.12 pp in eight older editions tested |
| US 12-month inflation | BLS `CUUR0000SA0` | Dec 2026 edition within 0.07 pp over 788 months. Early years of older editions differ by up to 0.6 pp, with a typical gap of 0.06 pp |
| US GDP growth, Dec 2026 edition | BEA `A191RX`, from its public quarterly file | Identical over 266 quarters |
| **UK 12-month inflation** | ONS CPI, CPIH and RPI | **Three different indices** |

**The UK unemployment problem.** The history before April 1992 does not match ONS, and OECD's notes do not say why. Models therefore read UK unemployment from April 1992 only. The start date is in `catalogue/series.yaml`.

**The UK inflation problem.** OECD labels the series "CPI All items" throughout. The data say otherwise [L]:

| Editions | Index that matches | Average gap to it | Average gap to CPI |
|---|---|---|---|
| Feb 1999–Feb 2007 | RPI | 0.02–0.03 pp | 1.0–1.1 pp |
| Mar 2007–May 2018 | CPI | 0.03–0.04 pp | 0.03–0.04 pp |
| Jun 2018–Dec 2026 | CPIH | 0.03–0.04 pp | 0.2–0.6 pp |

Gaps are averages over the last six years of the 18 editions tested. The dataset notes we read do not mention either change. Used as it stands, this series would train a model on one index and score it on another, and report the difference as forecast error.

**What MacroTelos does:** UK inflation always means **CPI**, using the OECD editions of March 2007 to May 2018, which hold CPI, and ONS versions from June 2018.

- ONS keeps 134 earlier versions of the index (`D7BT`), going back to late 2015, so recent vintages have exact dates [L]. On 19 January 2016 it published twice, the second time on a new base year. **Trap:** the date listed beside each version is when it was *replaced*. The publication date is the `releaseDate` inside the file, in UK time [L].
- The index starts in January 1988, so UK CPI history starts there for every date. ONS titled an older version "Estimated pre-97", so the earliest years are estimates [L].
- For dates before 31 March 2007 we use the March 2007 edition, cut back by a 31-day publication delay, and give it the weaker label. ONS policy is not to revise CPI except in limited circumstances, and it reports two revisions since 1996 [S: [December 2025 policy](https://www.ons.gov.uk/economy/inflationandpriceindices/articles/revisionsandcorrectionoferrorspoliciesforconsumerpriceinflationstatistics/december2025/pdf)].
- The 12-month rates in the OECD editions from March 2007 to May 2018 differ from today's CPI by 0.04 pp on average and 0.13 pp at most, which rounding of the index can explain [L].

**Other traps in this dataset**

- **Annual rates.** US GDP is stated at annual rates in every edition. All countries' GDP was, until the September 2002 edition, when UK levels fall to exactly a quarter [L]. Growth rates are unaffected. Levels must never be compared across editions or countries.
- **Base years.** The notes list changes at July 1999, July 2004, April 2009, November 2013 and September 2018. The data agree on the first four, but the last one happens in the **October** 2018 edition [L]. Trust the data.
- **UK unemployment is a three-month average**, labelled by its middle month. Only that dating matches ONS, figure for figure [L]. The December 2026 edition ends at August 2026 [L].
- **Blocked parameters.** `firstNObservations` and `lastNObservations` return HTTP 413 on this dataset [L]. Download whole series instead.
- **Publication time.** The `contentconstraint` query gave `2026-12-08T12:58:52Z` for the December 2026 edition [L]. It covers only the current edition. We date the current edition by when we downloaded it, which can only be later, so it saves a request and cannot cause look-ahead.

The licence is covered in section 3.

### ECB

- **Access:** `https://data-api.ecb.europa.eu/service/`, no key [L].
- **Vintages:** `includeHistory=true` returned 21 timestamped versions for euro area HICP inflation in the Real Time Database (`RTD`), from March 2024 to October 2026. It returned only the current version for the standard price (`ICP`) and national accounts (`MNA`) datasets [L].
- **Trap:** with `format=csvdata`, the history rows arrive **without any version date**, so revisions look like duplicate rows [L]. Use XML, where each dataset carries `validFromDate`.
- **Schema change:** the old `ICP` dataset stops at December 2025 and a new `HICP` dataset replaced it, with new item codes [L]. Connectors must expect this.
- **Licence:** free use with the ECB cited and changes stated [P: [disclaimer](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html)].

### World Bank

- **Access:** `https://api.worldbank.org/v2/`, no key. Up to 60 indicators and 4,000 URL characters per call [P].
- **Vintages:** source 57, "WDI Database Archives", holds 144 versions from April 1989 to November 2026. UK growth for 2015 appears in 79 of them, ranging from 2.14% to 2.62% [L].
- **Reliability:** one call timed out at 40 seconds and two took 19 seconds [L]. Use long timeouts and retries.
- **Licence:** CC BY 4.0 by default, with exceptions recorded per dataset [P: [licences](https://datacatalog.worldbank.org/public-licenses)].
- **Use:** structural cross-country comparison. Annual data gives too few observations for forecast evaluation.

### IMF

- **Access:** `https://api.imf.org/external/sdmx/2.1/` and `/3.0/`, no key needed for our calls [L]. 234 dataflows in 2.1 [L].
- **Vintages:** named datasets exist for recent periods only, such as `CPI_2026_JAN_VINTAGE`. For the World Economic Outlook, only October 2025 and April 2026 sit alongside the current edition [L]. That is too few to evaluate IMF forecasts through this API; older editions would need another route.
- **Licence:** IMF Data may be downloaded, copied, published and used with attribution [P: [terms](https://www.imf.org/en/about/copyright-and-terms)]. Commercial use asks for an email to the IMF, bulk automated download is prohibited without permission, and so is LLM training [P].
- **Old endpoint:** `www.imf.org/external/datamapper/api` returned HTTP 403 [L]. Do not use it.
- **Use:** small, targeted queries for cross-country comparison.

### FRED and ALFRED

- **Access:** key required. Version 2 adds bulk observations by release [P].
- **If permission is granted:** it would be a useful cross-check for US vintages with exact release dates. It would still carry `llm_use: deny`.

### Supporting sources

| Source | Status | Terms |
|---|---|---|
| UK ONS | Works, no key [L]. Dated versions of each series, plus a real-time GDP database current to the 2026 Q3 first estimate [L] | Open Government Licence v3.0 for most content [PA]. Automated tools **must send a user agent that identifies them and gives a contact** [L] |
| US BLS API | Works without a key: 25 queries/day, or 500 registered [L, S] | Public domain, except some images. Credit requested [PA] |
| US BEA | API needs a key; 100 requests/min [S, third party] | Public domain unless stated otherwise. Credit requested [PA] |
| Philadelphia Fed Real-Time Data Set | Works, no key. Real GDP has 245 vintages, 1965 Q4 to 2026 Q4 [L] | **Not verified.** Resolve before use |
| Survey of Professional Forecasters | Page reachable [L] | **Not verified**; some Moody's series are proprietary [S] |
| Federal Reserve Board (H.15 rates) | Works, no key [L] | Public domain unless marked [S] |
| US Treasury yield curve | Works, no key [L] | **Not verified** |
| Bank of England database | Works, no key [L] | Open Government Licence, with exchange-rate and Crown Dependency exceptions [S] |
| Eurostat | Works, no key [L] | **Not verified** |
| BIS policy rates | Works, no key [L] | **Not verified** |
| New York Fed r* estimates | Page lists data and code downloads [L] | **Not verified** |

No source marked "Not verified" enters the codebase until its terms are read and recorded.

## 3. Licensing

**The Apache-2.0 licence covers MacroTelos source code only.** It gives no rights over OECD, ONS or any other third-party data, or over files derived from them.

### What the OECD terms say

We read the [live page](https://www.oecd.org/en/about/terms-conditions.html) on 2026-12-20 [P]. It is marked "Last updated on 1 July 2024". Its section 3 ("Data") is identical to the [Internet Archive copy of 1 December 2026](https://web.archive.org/web/20261201234539/https://www.oecd.org/en/about/terms-conditions.html) that the table below was first based on. The policy file records who reviewed the terms, and when. Without a signature the code refuses to download or store the data.

| Question | Finding | Status |
|---|---|---|
| Local storage | Users may "copy, adapt, print, distribute, share and embed" the data for any purpose, including commercial use. OECD's [API guidance](https://web.archive.org/web/20261123121648/https://www.oecd.org/en/data/insights/data-explainers/2024/11/Api-best-practices-and-recommendations.html) also recommends storing results locally | **Allowed** [PA] |
| Automated retrieval | APIs are offered for this purpose. Limit of 60 data downloads an hour. VPNs and anonymised sources are not permitted. OECD may limit or block an IP address that strains the service | **Allowed within limits** [PA] |
| Redistribution | Covered by the same sentence, with credit to the OECD | **Allowed with credit** [PA] |
| Derived research outputs | "Adapt" is covered. Anyone sharing or licensing work made from the data must pass on the same credit requirement | **Allowed, with a condition** [PA] |
| Statistical and machine learning use | "For any purpose". We found no clause on machine learning or AI | **No restriction found** [PA] |
| Deleting data if access ends | No clause found that requires it | **No requirement found** [PA] |
| Third-party ownership | **The user must check** the dataset's metadata for other owners | See below |

### Third-party ownership

The permission covers data without extra restrictions, and OECD does not promise that it owns everything. We read the dataset's metadata through the API [L]:

- The fields for data source, dissemination agency and recommended use limits are **empty in all 1,044 rows**.
- The description says the figures come from national statistical institutes and OECD.
- We found no mention of copyright, licences or third-party restrictions.

Empty fields are not proof that no one else has rights. For the US and UK this matters less, because the national sources are open in their own right: BLS and BEA are public domain, and ONS uses the Open Government Licence [PA]. **This reasoning does not carry over to other countries**, which need their own check before they are added.

### Credits to show

| Source | Text |
|---|---|
| OECD | `OECD (year), "Short-term economic statistics revisions", OECD Data Explorer, <URL> (accessed on <date>)`, following the format in the terms |
| ONS | `Source: Office for National Statistics licensed under the Open Government Licence v.3.0`, the wording ONS asks for on its [licences page](https://www.ons.gov.uk/methodology/geography/licences) [L] |
| BLS, BEA | `Source: U.S. Bureau of Labor Statistics` and `Source: U.S. Bureau of Economic Analysis`, wherever a check is reported |

Neither the OECD logo nor any wording that suggests endorsement may be used [PA].

### Policy in code

Each source has a reviewed policy file. The ingest layer enforces it, and an absent value means deny.

```yaml
# policies/oecd.yaml
source: oecd
terms_url: https://www.oecd.org/en/about/terms-conditions.html
terms_last_updated: 2024-07-01
terms_sha256: <hash of section 3>
reviewed_on: <date the live page was read>
reviewed_by: <name>       # ingestion refuses to run while this is empty
store: allow              # allow | deny | ask
redistribute: allow       # US and UK target series only
estimate: allow           # may be used to fit models
llm_use: ask              # decided in phase 8
attribution: "OECD (year), ..."
pass_on_credit: true      # shared outputs must keep the credit and the condition
max_requests_per_hour: 20 # well below the published 60
```

### Where data may go

| Place | Rule |
|---|---|
| User's own machine | Full raw responses and database |
| Git repository | Code and synthetic test data only. Never bulk data |
| Release files | No data at present. A small frozen extract, with its own data notice, is being considered |
| Scorecard and dashboard | Charts, tables and forecasts, each with source credits |

## 4. Why vintages matter: measured evidence

We compared the first published estimate of quarterly GDP growth with the December 2026 figure, using the OECD revisions database [L].

| Country | Quarters | Average first estimate | Average absolute revision | Largest revision | Quarters that changed sign |
|---|---|---|---|---|---|
| UK | 2005–2019 (60) | 0.30% | 0.29 pp | 1.26 pp | 6 |
| US | 2005–2019 (60) | 0.49% | 0.30 pp | 1.22 pp | 5 |
| Germany | 2005–2019 (60) | 0.29% | 0.34 pp | 0.98 pp | 6 |
| UK | 2022–2025 (16) | 0.19% | 0.17 pp | 0.64 pp | 3 |
| US | 2022–2025 (16) | 0.50% | 0.15 pp | 0.56 pp | 2 |
| Germany | 2022–2025 (16) | 0.03% | 0.17 pp | 0.73 pp | 5 |

For the UK, the typical revision is as large as the typical growth rate. A backtest on today's data would be testing against numbers nobody had.

Source: OECD (2026), "Short-term economic statistics revisions", OECD Data Explorer, https://data-explorer.oecd.org (accessed on 20 December 2026).

Three cautions:

- "First" means first in an OECD monthly edition, not the first national release.
- Revisions include changes of definition and method, not just new information.
- The 2022–2025 quarters are still being revised, so their figures will probably grow.

## 5. Standard schema

### Principles

1. **Append only.** Nothing is updated in place.
2. **Two time axes.** Every value has the period it describes and the time it became known.
3. **Raw first.** The exact response is stored and hashed before parsing, so any table can be rebuilt.
4. **Unknown is explicit.** Missing data and uncertain release dates are recorded, never guessed silently.

### Tables

This is the schema as built. `observation` has no primary key: a vintage can only be written once, and rule V02 refuses duplicate periods before that.

```sql
-- What a series is
CREATE TABLE series (
  series_id        TEXT PRIMARY KEY,   -- 'oecd.stes_rev.GBR.Q.B1GQ_Q'
  source           TEXT NOT NULL,
  source_key       TEXT NOT NULL,      -- exact upstream key
  concept          TEXT NOT NULL,      -- 'gdp_real', 'cpi_all', 'unemployment_rate'
  area             TEXT NOT NULL,      -- ISO 3166 alpha-3, or a versioned group 'EA20'
  frequency        TEXT NOT NULL,      -- D, M, Q, A
  unit             TEXT NOT NULL,
  seasonal_adj     TEXT NOT NULL,      -- 'SA', 'NSA', 'SCA', 'UNKNOWN'
  temporal_kind    TEXT NOT NULL       -- 'flow', 'stock', 'average', 'end_of_period'
);

-- One publication of a series
CREATE TABLE vintage (
  series_id        TEXT NOT NULL,
  vintage_id       TEXT NOT NULL,      -- 'ed:202612', 'rel:2026-12-16'
  issued_on        DATE NOT NULL,      -- decides which vintage is newest
  known_from       TIMESTAMPTZ NOT NULL,
  known_precision  TEXT NOT NULL,      -- 'timestamp', 'day', 'month'
  known_basis      TEXT NOT NULL,      -- 'publisher', 'self_captured', 'month_end_rule', 'assumed_lag'
  definition_id    TEXT NOT NULL,      -- what this vintage really measures, from the catalogue
  level_basis      TEXT NOT NULL,      -- 'quarterly', 'annual_rate', 'index', 'percent'
  history_status   TEXT NOT NULL,      -- 'full', or 'short' when under the series' own limit
  content_sha256   TEXT NOT NULL,      -- fingerprint of the figures, to spot a rewritten edition
  raw_sha256       TEXT NOT NULL,
  PRIMARY KEY (series_id, vintage_id)
);

-- Values within that publication
CREATE TABLE observation (
  series_id        TEXT NOT NULL,
  vintage_id       TEXT NOT NULL,
  period           INTEGER NOT NULL,   -- months or quarters since 1970
  period_start     DATE NOT NULL,
  period_end       DATE NOT NULL,
  value            DOUBLE,             -- NULL only when status says why
  status           TEXT NOT NULL,      -- see section 6
  source_flag      TEXT NOT NULL,      -- upstream flag, unchanged
  CHECK ((value IS NULL) = (status <> 'published'))
);

-- What a vintage measures is kept in catalogue/series.yaml, with its national source

-- Outcome of every validation rule, including passes
CREATE TABLE validation_result (
  raw_sha256       TEXT NOT NULL,
  rule_id          TEXT NOT NULL,      -- 'V01' ... see VALIDATION.md
  series_id        TEXT,
  vintage_id       TEXT,
  outcome          TEXT NOT NULL,      -- 'pass', 'note' or 'warn'. A 'fail' stores nothing
  detail           TEXT NOT NULL
);

-- Stored responses
CREATE TABLE raw_artifact (
  sha256           TEXT PRIMARY KEY,
  source           TEXT NOT NULL,
  parser           TEXT NOT NULL,      -- name and version
  request          TEXT NOT NULL,      -- credentials removed
  retrieved_at     TIMESTAMPTZ NOT NULL,
  http_status      INTEGER NOT NULL,
  media_type       TEXT NOT NULL
);
```

### The one rule for reading data

`as_of(t)` returns the **whole latest vintage** of each target known at time `t`. It never mixes values from different vintages. If `t` is a date, it means the **end of that day in UTC**. "Latest" means the latest issue, so a late rewrite of an old edition never replaces a newer one. Forecast outcomes must also have the **same `definition_id`** as the forecast.

Mixing is tempting, and wrong. For US consumer prices in January 2015, OECD editions before October 2018 show about 107.2 and later ones show 98.6 [L]. Nothing was revised: the index base year changed. Combining the two would create a false 8% fall in prices.

The metadata does not warn you. `BASE_PER` says `2015` in **every** edition, including the older ones where that cannot be right [L]. So rule V12 finds changes of base year from the figures, and the reported base year is not stored.

## 6. Handling known data problems

| Problem | Rule |
|---|---|
| **Missing values** | Store `NULL` with a status: `not_yet_published`, `not_collected`, `suppressed`, `not_applicable`, or `gap_unexplained`. Only `published` and `gap_unexplained` are used so far. Never fill at ingest. Models state their own treatment |
| **Silent gaps** | Compare every vintage with the expected calendar. A missing row inside a series becomes `gap_unexplained` until someone records the reason |
| **Real example** | US CPI for October 2025 was never collected. BLS publishes `-` with the note "Data unavailable due to the 2025 lapse in appropriations". OECD **simply omits the row**, with no flag [L]. Code that counts rows would treat September to November as one month |
| **Revisions** | Every edition is kept. Differences under a set tolerance are treated as rounding: editions contain both `98.6` and `98.5999999999999` for the same value [L] |
| **Changed definitions** | Every vintage has a `definition_id`, set from a committed catalogue and checked against the national source. An unexplained shift stops ingestion |
| **Short editions** | Kept as published. Marked `history_status = 'short'` when fewer years remain than the limit set for that series: 20, or 15 for UK CPI. A model that needs more data is recorded as "not run". History is never borrowed from another vintage |
| **Annual rates** | Recorded in `level_basis`. Growth is computed before any comparison |
| **Release dates** | Past OECD editions are dated to the month only. Treat edition `YYYYMM` as known from the **end of the last day** of that month, UTC. This can understate what a forecaster knew, never overstate it |
| **Our own captures** | From first use, every download is stored with an exact timestamp. Precision improves as the archive grows |
| **Sources without vintages** | Use `assumed_lag` with a documented publication delay. Results using one are labelled "pseudo-real-time backtest, assumed release date" |
| **Frequency differences** | Store native frequency. Aggregate only through a declared rule: average, sum or end of period. Incomplete quarters are flagged. No interpolation to a higher frequency |
| **Seasonal adjustment** | Adjusted series are revised as new data arrives. Use the vintage that existed at the time. Never adjust the full sample and then backtest |
| **Changing country groups** | `EA20` is a different series from `EA19`. Groups are versioned and never spliced automatically |
| **Rebasing** | Compute growth rates within a single vintage only |
| **Upstream format changes** | Contract tests compare expected dimensions and codes every week and fail loudly. A bot challenge or block is reported as "blocked", not as a data change |

### Preventing look-ahead bias

1. Models receive an `InformationSet` built by `as_of(t)`. They have no handle to the database.
2. Transformations, scaling, variable selection and tuning happen inside each forecast origin.
3. Automated tests plant a future value and confirm no model can reach it.
4. Every result records the vintages it used.

## 7. Open questions

- **When in the month past OECD editions appeared.** The December 2026 edition was published on 8 December and lacks November's consumer prices [L], which fits the month-end rule. No past edition of UK GDP needed an ONS publication from a later month to match [L].
- **Written terms** for the Philadelphia Fed, Eurostat, BIS and New York Fed. None is used until its terms are read and recorded.
- **Whether extracts may be sent to a language model** under the IMF and OECD terms. Nothing is sent to one now.

## 8. Reproducing the live checks

```text
OECD GDP vintages https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES_REVISIONS@DF_STES_REVISIONS,/USA+GBR+DEU.Q.B1GQ_Q...?startPeriod=2004-Q4&dimensionAtObservation=AllDimensions&format=csvfile
OECD all editions https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES_REVISIONS@DF_STES_REVISIONS,/USA+GBR.M.CP...?startPeriod=1955-01&format=csvfile   (repeat with M.UNEMP and Q.B1GQ_Q)
OECD metadata     https://sdmx.oecd.org/public/rest/v2/data/dataflow/OECD.SDD.STES/DSD_STES_REVISIONS@DF_STES_REVISIONS/4.0/*?attributes=msd&measures=none&format=csvfilewithlabels
OECD update time  https://sdmx.oecd.org/public/rest/contentconstraint/OECD.SDD.STES/CR_A_DSD_STES_REVISIONS@DF_STES_REVISIONS/
ONS indices       https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/{d7g7,l55o,czbh,d7bt}/mm23/data   (CPI, CPIH and RPI rates; CPI index)
ECB real time     https://data-api.ecb.europa.eu/service/data/RTD/M.S0.N.P_C_OV.A?startPeriod=2024-01&includeHistory=true
World Bank        https://api.worldbank.org/v2/sources/57/country/GBR/series/NY.GDP.MKTP.KD.ZG/time/YR2015/version/all?format=json&per_page=300
IMF vintage       https://api.imf.org/external/sdmx/2.1/data/IMF.STA,CPI_2026_JAN_VINTAGE/USA.CPI._T.IX.M?startPeriod=2025-06   (Accept: text/csv)
BLS gap           https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0
```

## 9. Further sources

[World Bank API limits](https://datahelpdesk.worldbank.org/knowledgebase/articles/898581-basic-call-structures) · [IMF API](https://data.imf.org/en/Resource-Pages/IMF-API) · [OECD API limits](https://www.oecd.org/en/data/insights/data-explainers/2024/11/Api-best-practices-and-recommendations.html) · [OECD restricted parameters](https://www.oecd.org/en/data/insights/data-explainers/2026/03/Restricted-API-parameter.html) · [BLS API FAQ](https://www.bls.gov/developers/api_faqs.htm) · [BLS copyright](https://www.bls.gov/bls/linksite.htm) · [BEA copyright](https://www.bea.gov/help/faq/147) · [Fed Board disclaimer](https://www.federalreserve.gov/disclaimer.htm) · [Bank of England legal](https://www.bankofengland.co.uk/legal) · [ONS terms](https://www.ons.gov.uk/help/termsandconditions) · [ONS fair use](https://www.ons.gov.uk/help/fairusepolicy) · [Open Government Licence](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) · [BEA limits, third party](https://ua-libraries-research-data-services.github.io/UALIB_ScholarlyAPI_Cookbook/overview/bea.html) · [Philadelphia Fed real-time data](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/real-time-data-set-for-macroeconomists)
