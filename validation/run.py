"""The full validation run, on artificial data. Allow about three hours over 8 processes.

    uv run python -m validation.run              # every part, then the report
    uv run python -m validation.run fits units   # some parts only

Each part saves its results in data/validation, which is never committed. validation/report.py
turns them into validation/REPORT.md. Every part must come from the same commit, with no uncommitted
changes. The settings below were fixed before the run, and its seeds were never used in design.
"""

import argparse
import hashlib
import itertools
import json
import os
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from multiprocessing import get_context
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import numpy as np

from macrotelos.core.config import load_settings
from macrotelos.core.errors import CannotForecastError
from macrotelos.core.periods import Measure
from macrotelos.data.catalogue import Catalogue, load_catalogue
from macrotelos.data.licence import LicenceBook
from macrotelos.data.pipeline import Workspace
from macrotelos.data.synthetic import synthetic_catalogue
from macrotelos.econometrics.autoregression import AutoregressionFits
from macrotelos.forecasting.benchmarks import BENCHMARKS
from macrotelos.forecasting.engine import MODELS, kind_of_target, make_for_dates, make_forecasts
from macrotelos.forecasting.estimated import ESTIMATED
from macrotelos.forecasting.origins import HORIZONS
from macrotelos.forecasting.records import Forecast, ForecastStore
from tests.reproduction.test_forecast_numbers import demo_workspace
from validation import faults
from validation.close import natural, varied
from validation.coverage import Case, compare_ways, one_draw
from validation.histories import NOW, draw_history, made_and_changed
from validation.judge import FITS, judge
from validation.lags import SETTINGS as LAG_SETTINGS
from validation.lags import against_the_library, lag_found
from validation.planted import plant
from validation.series import SETTINGS, Recipe, recipes

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "data" / "validation"

# Everything that decides what is run. The report copies it in full.
CONFIGURATION: dict[str, Any] = {
    "lags": {"seed": 3101, "against_library": 400, "true_lag": 1000},
    "fits": {
        "seed": 3201,
        "criterion_5": {"series": 200, "airline": 300, "arma": 200, "damped": 250},
        "criterion_8": [
            {"kind": "airline", "figures": 230, "series": 1000},
            {"kind": "airline", "figures": 456, "series": 1000},
            {"kind": "arma", "figures": 176, "series": 500},
            {"kind": "arma", "figures": 266, "series": 500},
            {"kind": "damped", "figures": 138, "series": 500},
            {"kind": "damped", "figures": 412, "series": 500},
        ],
        "shortest_for_a_past_date": {"series": 200, "airline": 72, "arma": 40, "damped": 60},
    },
    # Added after the first two full runs. See validation/close.py.
    "close": {
        "seed": 3801,
        "series": 200,
        "airline": 300,
        "arma": 266,
        "damped": 412,
        "every": 5,
        "most_cases_a_series": 3,
        "variants": 200,  # of the series on which the fault was found, for each size of noise
        "noise": [0.01, 0.03, 0.1],
    },
    "planted": {"seed": 3301, "series": 100, "airline": 230, "arma": 176, "damped": 138},
    "units": {
        "seed": 3401,
        "series": 200,
        "airline": 230,
        "arma": 176,
        "damped": 138,
        "ar_quarterly": 176,
        "ar_monthly": 230,
    },
    "histories": {"seed": 3501, "histories": 1000},
    "coverage": {
        "seed": 3601,
        "draws": 5000,
        "judged": [
            ["ar_bic", "level", 500, 2],
            ["ar_bic", "index", 500, 5],
            ["ar_bic", "rate", 500, 7],
            ["arma_11", "level", 500, 2],
            ["airline", "index", 500, 5],
            ["damped_trend", "rate", 500, 7],
        ],
        # The shortest samples behind real forecasts of 2005 to 2019, counted from the stored
        # ones: first at the main horizon, then at the longest one.
        "reported_only": [
            ["ar_bic", "level", 179, 2],
            ["ar_bic", "index", 229, 5],
            ["ar_bic", "rate", 147, 7],
            ["arma_11", "level", 179, 2],
            ["airline", "index", 229, 5],
            ["damped_trend", "rate", 147, 7],
            ["ar_bic", "level", 176, 5],
            ["ar_bic", "index", 229, 14],
            ["ar_bic", "rate", 138, 16],
            ["arma_11", "level", 176, 5],
            ["airline", "index", 229, 14],
            ["damped_trend", "rate", 138, 16],
        ],
    },
    "ways": {"seed": 3701, "series": 40, "figures": [500, 229]},
    "repeat": {"dates": ["2010-06-30", "2018-06-30", "2026-06-30"], "processes": [1, 3]},
}
BLOCK = 50  # draws handled together


@dataclass(frozen=True)
class Part:
    """One part of the run: its jobs, and the function that does one of them."""

    jobs: Callable[[], list[tuple[Any, ...]]]
    work: Callable[..., dict[str, Any]]


def lag_jobs() -> list[tuple[Any, ...]]:
    c = CONFIGURATION["lags"]
    compared = [("library", s, i) for s in LAG_SETTINGS for i in range(c["against_library"])]
    return compared + [("truth", s, 5000 + i) for s in LAG_SETTINGS for i in range(c["true_lag"])]


def lag_work(what: str, setting: str, number: int) -> dict[str, Any]:
    seed = CONFIGURATION["lags"]["seed"]
    if what == "truth":
        return {"what": what, "setting": setting, "lag": lag_found(setting, seed, number)}
    return {"what": what, "setting": setting, **asdict(against_the_library(setting, seed, number))}


def fit_jobs() -> list[tuple[Any, ...]]:
    c = CONFIGURATION["fits"]
    jobs: list[tuple[Any, ...]] = []
    for kind in SETTINGS:
        five, short = c["criterion_5"], c["shortest_for_a_past_date"]
        jobs += [("5", r) for r in recipes(kind, five[kind], five["series"], c["seed"])]
        jobs += [("8 short", r) for r in recipes(kind, short[kind], short["series"], c["seed"])]
    for one in c["criterion_8"]:
        jobs += [("8", r) for r in recipes(one["kind"], one["figures"], one["series"], c["seed"])]
    return jobs


def fit_work(criterion: str, recipe: Recipe) -> dict[str, Any]:
    verdict = judge(recipe)
    found = verdict.estimate
    return {
        "criterion": criterion,
        **asdict(recipe),
        "converged": verdict.converged,
        "retried": found is None or found.retried,
        "at_limit": found is not None and found.at_limit,
        "weakly_identified": found is not None and found.weakly_identified,
        "library_shortfall": found.library_shortfall if found else None,
        "short": verdict.short,
        "formula_gap": verdict.formula_gap,
        "parameter_gap": verdict.parameter_gap,
        "forecast_gap": verdict.forecast_gap,
        "reference_short": verdict.reference_short,
        "faults": verdict.faults,
    }


def close_jobs() -> list[tuple[Any, ...]]:
    c = CONFIGURATION["close"]
    made: list[tuple[Any, ...]] = [
        ("natural", r) for kind in SETTINGS for r in recipes(kind, c[kind], c["series"], c["seed"])
    ]
    seeds = itertools.product(range(len(c["noise"])), range(c["variants"]))
    return [*made, *(("varied", place) for place in seeds)]


def close_work(what: str, which: Any) -> dict[str, Any]:
    c = CONFIGURATION["close"]
    if what == "natural":
        first = CONFIGURATION["fits"]["shortest_for_a_past_date"][which.kind]
        looked, cases = natural(which, first, c["every"], c["most_cases_a_series"])
        source: dict[str, Any] = {"kind": which.kind, "seed": which.seed}
    else:
        size, number = which
        looked, cases = 1, [varied(c["noise"][size], (c["seed"] + 1 + size, number))]
        source = {"kind": "damped", "seed": (c["seed"] + 1 + size, number)}
    return {
        "what": what,
        **source,
        "looked": looked,
        "cases": [
            {
                "figures": one.figures,
                "second_top_lower_by": one.second_top_lower_by,
                "converged": one.verdict.converged,
                "retried": one.verdict.estimate is None or one.verdict.estimate.retried,
                "short": one.verdict.short,
                "forecast_gap": one.verdict.forecast_gap,
                "faults": one.verdict.faults,
            }
            for one in cases
        ],
    }


def planted_jobs() -> list[tuple[Any, ...]]:
    c = CONFIGURATION["planted"]
    return [(r,) for kind in SETTINGS for r in recipes(kind, c[kind], c["series"], c["seed"])]


def planted_work(recipe: Recipe) -> dict[str, Any]:
    trials = [{**asdict(t), "recipe": None} for t in plant(recipe)]
    return {"kind": recipe.kind, "setting": recipe.setting, "seed": recipe.seed, "trials": trials}


def unit_jobs() -> list[tuple[Any, ...]]:
    c = CONFIGURATION["units"]
    made = [
        ("search", r) for kind in SETTINGS for r in recipes(kind, c[kind], c["series"], c["seed"])
    ]
    growth = recipes("arma", c["ar_quarterly"], c["series"], c["seed"] + 1)
    monthly = recipes("arma", c["ar_monthly"], c["series"], c["seed"] + 2)
    return [*made, *(("lags up to 4", r) for r in growth), *(("lags up to 13", r) for r in monthly)]


def unit_work(what: str, recipe: Recipe) -> dict[str, Any]:
    """Fit the series as it is (100 x log) and divided by 100 (log). Compare what has no unit."""
    x = recipe.make()
    weak = False
    if what == "search":
        both = [FITS[recipe.kind](y).fit(len(y) - 1).search for y in (x, x / 100)]
        one, other = (found.parameters for found in both if found is not None)
        weak = any(found.weakly_identified for found in both if found is not None)
    else:
        most = int(what.rsplit(maxsplit=1)[-1])
        one, other = (AutoregressionFits(y, most).fit(len(y) - 1).parameters for y in (x, x / 100))
        one, other = one[1:], other[1:]  # the constant has a unit
    same_lag = len(one) == len(other)
    gap = float(np.abs(one - other).max(initial=0.0)) if same_lag else None
    return {
        "model": recipe.kind if what == "search" else f"autoregression, {what}",
        "setting": recipe.setting,
        "seed": recipe.seed,
        "weakly_identified": weak,
        "gap": gap,
    }


def history_jobs() -> list[tuple[Any, ...]]:
    return [(i,) for i in range(CONFIGURATION["histories"]["histories"])]


def history_work(number: int) -> dict[str, Any]:
    catalogue = synthetic_catalogue(load_catalogue(ROOT / "catalogue" / "series.yaml"))
    licences = LicenceBook.load(ROOT / "policies")
    history = draw_history(CONFIGURATION["histories"]["seed"], number)
    made, changed = made_and_changed(history, catalogue, licences, ESTIMATED)
    return {"number": number, "change": history.change, "made": made, "changed": changed}


def coverage_jobs() -> list[tuple[Any, ...]]:
    c = CONFIGURATION["coverage"]
    starts = range(0, c["draws"], BLOCK)
    return [
        (judged, Case(*case), start)
        for judged in ("judged", "reported_only")
        for case in c[judged]
        for start in starts
    ]


def coverage_work(judged: str, case: Case, start: int) -> dict[str, Any]:
    seed = CONFIGURATION["coverage"]["seed"]
    held: Counter[int] = Counter()
    refused: Counter[str] = Counter()
    for draw in range(start, start + BLOCK):
        try:
            held.update(one_draw(case, seed, draw, fast=True).held)
        except CannotForecastError as problem:
            refused[str(problem)] += 1
    return {
        "judged": judged == "judged",
        **asdict(case),
        "draws": BLOCK,
        "held_80": held[80],
        "held_95": held[95],
        "refused": dict(refused),
    }


def way_jobs() -> list[tuple[Any, ...]]:
    c = CONFIGURATION["ways"]
    cases: list[tuple[str, Measure, int]] = [
        ("airline", "index", 5),
        ("arma_11", "level", 2),
        ("damped_trend", "rate", 7),
    ]
    return [
        (Case(model, measure, figures, steps), i)
        for figures in c["figures"]
        for model, measure, steps in cases
        for i in range(c["series"] // len(c["figures"]))
    ]


def way_work(case: Case, draw: int) -> dict[str, Any]:
    """Forecast one series with the package itself and in one sweep. Return the differences."""
    seed = CONFIGURATION["ways"]["seed"]
    return {**asdict(case), "draw": draw, **asdict(compare_ways(case, seed, draw))}


def fault_jobs() -> list[tuple[Any, ...]]:
    return [()]


def fault_work() -> dict[str, Any]:
    found = [
        {"number": f.number, "name": f.name, "caught": caught, "by": why}
        for f, caught, why in faults.results(side_by_side=6)
    ]
    return {"faults": found}


def repeat_jobs() -> list[tuple[Any, ...]]:
    return [(n,) for n in CONFIGURATION["repeat"]["processes"]]


def repeat_work(processes: int) -> dict[str, Any]:
    """Make every forecast for some dates, write them to one file, and return its hash."""
    days = [date.fromisoformat(d) for d in CONFIGURATION["repeat"]["dates"]]
    with demo_workspace() as space:
        known = [space.known_at(day) for day in days]
        made = [
            f for one in make_for_dates(known, space.catalogue, NOW, MODELS, processes) for f in one
        ]
        expected = planned(space.catalogue, days)
    text = "\n".join(json.dumps(asdict(f), default=str, sort_keys=True) for f in made)
    return {
        "processes": processes,
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
        "bytes": len(text.encode()),
        "planned": expected,
        "counts": count(made),
    }


def planned(catalogue: Catalogue, days: Sequence[date]) -> int:
    """Count the forecasts there should be, from the lists of targets, models and horizons."""
    kinds = [kind_of_target(catalogue, target) for target in catalogue.targets]
    return sum(
        len(MODELS[measure]) * len(HORIZONS[frequency])
        for day in days
        for frequency, measure in kinds
        if frequency == "M" or day.month % 3 == 0
    )


def count(forecasts: Sequence[Forecast]) -> dict[str, Any]:
    """Count what was made, failed or not run, with reasons and labels. No figure is read."""
    out: dict[str, Any] = {}
    for f in forecasts:
        one = out.setdefault(f"{f.model}, {f.target}", Counter())
        one[f.status] += 1
        if f.status == "not_made":
            one["reason: " + reason_kind(f.reason)] += 1
        for label in ("at_limit", "weakly_identified", "retried"):
            one[label] += bool(getattr(f, label))
        # Horizons share their fits, so past fits are counted at the first horizon only.
        if f.horizon == 0 and f.refits is not None:
            one["past fits"] += f.refits
            one["past fits retried"] += f.refits_retried or 0
            for name in ("refits_failed", "carried", "unfitted"):
                one[f"past dates {name}"] += len((getattr(f, name) or "").split())
    return {name: dict(one) for name, one in sorted(out.items())}


def reason_kind(reason: str) -> str:
    """Remove numbers and series names, so that reasons can be counted and hold no figure."""
    words = [w for w in reason.split() if not any(c.isdigit() for c in w) and "." not in w[:-1]]
    return " ".join(words)


def stored_jobs() -> list[tuple[Any, ...]]:
    return [()]


def stored_work() -> dict[str, Any]:
    """Count the forecasts stored on this computer from real data. No accuracy is measured.

    The benchmarks are also made again, to show that step 2B left every one of them unchanged.
    """
    settings = load_settings(os.environ)
    with ForecastStore(settings.data_dir / "forecasts.duckdb") as store:
        forecasts = store.read()
    dates = sorted({f.origin for f in forecasts})
    stored = {f.key: f for f in forecasts}
    with Workspace.open(settings) as space:
        expected = planned(space.catalogue, dates)
        again = [
            f
            for day in dates
            for f in make_forecasts(space.known_at(day), space.catalogue, NOW, BENCHMARKS)
        ]
    return {
        "first": str(dates[0]),
        "last": str(dates[-1]),
        "dates": len(dates),
        "planned": expected,
        "stored": len(forecasts),
        "benchmarks": len(again),
        "benchmarks_unchanged": sum(
            f.key in stored and f.says_the_same(stored[f.key]) for f in again
        ),
        "counts": count(forecasts),
    }


def suite_jobs() -> list[tuple[Any, ...]]:
    return [()]


def suite_work() -> dict[str, Any]:
    """Run every test and check that GitHub runs, and list the result of each test."""
    tool = Path(sys.executable).parent
    checks: dict[str, list[str | Path]] = {
        "lint": [tool / "ruff", "check", "."],
        "format": [tool / "ruff", "format", "--check", "."],
        "types": [tool / "mypy"],
        "imports": [tool / "lint-imports"],
    }
    found: dict[str, Any] = {name: _passes(command) for name, command in checks.items()}
    with tempfile.TemporaryDirectory() as folder:
        needs = Path(folder) / "requirements.txt"
        export: list[str | Path] = [
            "uv",
            "export",
            "--quiet",
            "--no-emit-project",
            "--output-file",
            needs,
        ]
        audit: list[str | Path] = [tool / "pip-audit", "--requirement", needs, "--disable-pip"]
        found["audit"] = _passes(export) and _passes(audit)
        results, measured = Path(folder) / "tests.xml", Path(folder) / "coverage.json"
        pytest = [sys.executable, "-m", "pytest", "-q", "-n", "8", "--dist", "worksteal"]
        report = [f"--junitxml={results}", "--cov", f"--cov-report=json:{measured}"]
        found["tests"] = _passes([*pytest, *report])
        cases = ElementTree.parse(results).getroot().iter("testcase")  # noqa: S314 - our own file
        found["cases"] = [
            {"name": f"{c.get('classname')}::{c.get('name')}", "passed": len(c) == 0} for c in cases
        ]
        found["coverage"] = json.loads(measured.read_text())["totals"]["percent_covered"]
    return found


def _passes(command: Sequence[str | Path]) -> bool:
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603
    if done.returncode:
        print(done.stdout[-3000:], done.stderr[-3000:], sep="\n")
    return done.returncode == 0


PARTS: dict[str, Part] = {
    "lags": Part(lag_jobs, lag_work),
    "fits": Part(fit_jobs, fit_work),
    "close": Part(close_jobs, close_work),
    "planted": Part(planted_jobs, planted_work),
    "units": Part(unit_jobs, unit_work),
    "histories": Part(history_jobs, history_work),
    "coverage": Part(coverage_jobs, coverage_work),
    "ways": Part(way_jobs, way_work),
    "faults": Part(fault_jobs, fault_work),
    "repeat": Part(repeat_jobs, repeat_work),
    "suite": Part(suite_jobs, suite_work),
    "stored": Part(stored_jobs, stored_work),
}
# These start their own processes, so their jobs run one after another.
ALONE = {"faults", "repeat", "suite", "stored"}


def commit() -> str:
    """Return the current commit, or stop if any file differs from it."""

    def git(*words: str) -> str:
        command = ["git", *words]
        return subprocess.run(  # noqa: S603
            command, cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    if git("status", "--porcelain"):
        raise SystemExit("There are uncommitted changes. Commit them first.")
    return git("rev-parse", "HEAD")


def do(name: str, workers: int) -> dict[str, Any]:
    """Run one part and return its results, with the commit and the time taken."""
    part, before = PARTS[name], commit()
    jobs = part.jobs()
    started, clock = datetime.now(UTC), time.perf_counter()
    if name in ALONE:
        found = [part.work(*job) for job in jobs]
    else:
        with ProcessPoolExecutor(workers, get_context("spawn")) as pool:
            size = max(1, min(20, len(jobs) // (workers * 8)))
            found = list(pool.map(part.work, *zip(*jobs, strict=True), chunksize=size))
    if commit() != before:
        raise SystemExit("The code changed during the run.")
    return {
        "part": name,
        "commit": before,
        "started": started.isoformat(timespec="seconds"),
        "seconds": round(time.perf_counter() - clock, 1),
        "processes": 1 if name in ALONE else workers,
        "configuration": CONFIGURATION.get(name, {}),
        "results": found,
    }


def main(words: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the full validation on artificial data.")
    parser.add_argument("parts", nargs="*", help=f"some of: {', '.join(PARTS)}")
    parser.add_argument("--workers", type=int, default=8)
    chosen = parser.parse_args(words)
    unknown = set(chosen.parts) - set(PARTS)
    if unknown:
        parser.error(f"unknown parts: {', '.join(sorted(unknown))}")
    # One thread each: the processes already use every core.
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name in chosen.parts or [p for p in PARTS if p != "stored"]:
        found = do(name, chosen.workers)
        (RESULTS / f"{name}.json").write_text(json.dumps(found, default=str), encoding="utf-8")
        print(f"{name}: {len(found['results'])} jobs in {found['seconds']:.0f} s", flush=True)


if __name__ == "__main__":
    main()
