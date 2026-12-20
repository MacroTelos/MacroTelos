# Data licences

The Apache-2.0 licence covers the MacroTelos source code only. It does not cover third-party data or files made from it. Each source keeps its own terms.

**This repository contains no downloaded data files.** The software saves data to a folder on your computer that Git ignores. All data used in the automated tests and the demonstration is synthetic.

**Some pages here are made from OECD and ONS data:** the charts in `docs/figures/`, `docs/DATA_QUALITY.md`, and the tables of results in `README.md` and `docs/`. Apache-2.0 does not cover them. You may share them if you show the credits below and pass on OECD's condition that others do the same.

| Source | Used for | Terms | Credit that must be shown | Status |
|---|---|---|---|---|
| OECD, Short-term economic statistics revisions | Main data | [OECD terms, section 3](https://www.oecd.org/en/about/terms-conditions.html) | `OECD (2026), "Short-term economic statistics revisions", OECD Data Explorer`, with the link and the date accessed. Anyone you share it with must also show this credit. | Signed 2026-12-20. In use |
| UK Office for National Statistics | UK consumer prices from June 2018, and checks on UK series | [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/) | `Source: Office for National Statistics licensed under the Open Government Licence v.3.0` | Signed 2026-12-20. In use |
| US Bureau of Labor Statistics | Checks on US series | [Linking and copyright information](https://www.bls.gov/bls/linksite.htm) | `Source: U.S. Bureau of Labor Statistics` | Signed 2026-12-20. In use |
| US Bureau of Economic Analysis | One check of US GDP growth, done by hand | Public domain | `Source: U.S. Bureau of Economic Analysis` | Not used by the software |
| Synthetic | Tests and demonstration | Made by this project | `SYNTHETIC DATA made by MacroTelos. Not real statistics.` | In use |

FRED and ALFRED are not used. Their terms restrict storage and use in machine learning.

## How a source is approved

Each source has a file in `policies/`. The code refuses to download, store or use a source until a named person has read the live terms and filled in `reviewed_by` and `reviewed_on`. A permission that is missing means no.

The evidence behind each file is in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).
