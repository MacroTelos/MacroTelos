# Contributing

Thank you for helping. This is an independent research project, so correctness matters more than speed.

## Set up

You need [uv](https://docs.astral.sh/uv/). It installs the right version of Python for you.

```bash
uv sync --locked
```

## Before you open a pull request

```bash
uv run ruff check . && uv run ruff format --check .
```

```bash
uv run mypy
```

```bash
uv run lint-imports
```

```bash
uv run pytest
```

The tests never use the network. Tests against the live sources are separate, and need a signed policy:

```bash
uv run pytest -m contract --force-enable-socket
```

If you have downloaded the OECD data, this checks your copy against the criteria in [docs/VALIDATION.md](docs/VALIDATION.md):

```bash
uv run pytest -m realdata
```

## Research rules

These protect the results. Please do not work around them.

- **One way to read data.** Models read only through `InformationSet`, never from the database.
- **One whole version.** Never combine figures from different vintages. Compute growth rates inside one vintage.
- **Do not trust labels.** Check every series against its national source. One "CPI" series turned out to be three different indices.
- **Never fill a gap.** Store missing figures as missing, with a reason.
- **Declare first.** Publish experiment settings before seeing results. Afterwards, make a new version instead of changing the old one.
- **Report everything.** Every model tried is reported, including failures, with a simple benchmark and an interval.
- **Careful words.** Do not say that one model beats another unless it meets the standard in the [methodology](docs/ECONOMIC_METHODOLOGY.md), section 6. Do not use causal words for predictive results.

## Rules for changes

- **Data.** Never commit downloaded data. Use synthetic data in tests.
- **New source.** Add a signed policy file, a check against the national statistics and a contract test.
- **New validation rule.** Add a test with a planted fault that the rule must catch.
- **Failing test.** Never loosen a test or a limit to make it pass. Report the failure.
- **Secrets.** Never commit keys or contact details. Each person sets their own `MACROTELOS_CONTACT_URL`.

## Use of AI tools

MacroTelos is developed with AI-assisted software engineering, and AI-assisted contributions are welcome. You are responsible for what you submit: read it, test it and be able to explain it. Credit the tool in the commit message with a `Co-Authored-By` line.

By contributing you agree that your work is licensed under Apache-2.0.
