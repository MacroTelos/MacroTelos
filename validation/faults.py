"""Put known faults into a copy of the code, one at a time. The tests must notice every one.

Run with `uv run python -m validation.faults`. The code itself is never changed.
"""

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
PARTS = ("src", "tests", "validation", "catalogue", "policies", "pyproject.toml")
ECONOMETRICS = "src/macrotelos/econometrics/"
FORECASTING = "src/macrotelos/forecasting/"


@dataclass(frozen=True)
class Fault:
    """One mistake: the text to replace in one or more files, and the check that must fail."""

    number: int
    name: str
    changes: tuple[tuple[str, str, str], ...]
    caught_by: tuple[str, ...]


FAULTS = (
    Fault(
        1,
        "The AR lag is chosen on the whole edition and used for every past error",
        (
            (
                ECONOMETRICS + "autoregression.py",
                "found = fit_autoregression(self._x[: end + 1], self._most)",
                "found = fit_autoregression(\n"
                "            self._x[: end + 1], len(fit_autoregression(self._x, self._most)) - 1\n"
                "        )",
            ),
        ),
        ("tests/unit/test_estimated.py", "-k", "cut_there and ar_bic"),
    ),
    Fault(
        2,
        "Parameters are estimated on the whole edition and used for past errors",
        (
            (
                ECONOMETRICS + "damped_trend.py",
                "        problem = DampedTrendProblem(self._y[: end + 1])",
                "        end = len(self._y) - 1\n"
                "        problem = DampedTrendProblem(self._y[: end + 1])",
            ),
        ),
        ("tests/unit/test_estimated.py", "-k", "cut_there and damped_trend"),
    ),
    Fault(
        3,
        "Fitting dates are counted from the start, so the forecast uses old parameters",
        (
            (
                FORECASTING + "estimated.py",
                "if (last - position) % every == 0:",
                "if position % every == 0:",
            ),
        ),
        ("tests/unit/test_estimated.py", "-k", "schedule and arma"),
    ),
    Fault(
        4,
        "A fit starts from the answer of a later fit in the same edition",
        (
            (
                ECONOMETRICS + "airline.py",
                "        found = estimate(AirlineProblem(self._w[: end - LOST + 1]), "
                "self.surface(end))",
                "        problem = AirlineProblem(self._w[: end - LOST + 1])\n"
                "        if end < len(self._p) - 1:\n"
                "            later = self.fit(len(self._p) - 1).parameters\n"
                "            problem.library_answer = lambda: later\n"
                "        found = estimate(problem, self.surface(end))",
            ),
        ),
        ("tests/unit/test_estimated.py", "-k", "cut_there and airline"),
    ),
    Fault(
        5,
        "Figures are scaled by the spread of the whole edition",
        (
            (
                FORECASTING + "estimated.py",
                "        return damped_trend.DampedTrendFits(figures), 0",
                "        self.__dict__['spread'] = figures.std()\n"
                "        return damped_trend.DampedTrendFits(figures / figures.std()), 0\n\n"
                "    def _in_target_units(\n"
                "        self, figures: Floats, ends: Positions, path: Floats\n"
                "    ) -> Floats:\n"
                "        return path * self.__dict__['spread']",
            ),
        ),
        ("tests/unit/test_estimated.py", "-k", "cut_there and damped_trend"),
    ),
    Fault(
        6,
        "A model reads outcomes to choose a setting",
        (
            (
                FORECASTING + "estimated.py",
                "from macrotelos.forecasting.origins import HORIZONS",
                "from macrotelos.forecasting.origins import HORIZONS\n"
                "from macrotelos.forecasting.outcomes import OutcomeBook",
            ),
        ),
        ("lint-imports",),
    ),
    Fault(
        7,
        "The 12-month change is taken over 11 months",
        (
            (
                FORECASTING + "estimated.py",
                '    over = CHANGE_OVER["index"]\n',
                '    over = CHANGE_OVER["index"] - 1\n',
            ),
        ),
        ("tests/unit/test_estimated.py", "-k", "steady_pattern"),
    ),
    Fault(
        8,
        "Figures are fitted in log units but reported as 100 x log",
        (
            (
                FORECASTING + "estimated.py",
                "np.asarray(100 * np.log(figures))",
                "np.asarray(np.log(figures))",
            ),
        ),
        ("tests/unit/test_estimated.py", "-k", "own_units or steady_pattern"),
    ),
    Fault(
        9,
        "The library stops after one step, without a warning, and nothing checks its answer",
        (
            (ECONOMETRICS + "estimation.py", "LIBRARY_STEPS = 500", "LIBRARY_STEPS = 1"),
            (
                ECONOMETRICS + "estimation.py",
                "    x, height = climb(f, begin, box) or (begin, -np.inf)",
                "    return Estimate(begin, first, False, False, 0.0, False)",
            ),
        ),
        ("tests/econometrics/test_estimation.py", "-k", "meets_every_requirement"),
    ),
    Fault(
        10,
        "The retry starts from random values",
        (
            (
                ECONOMETRICS + "estimation.py",
                "minimize(depth, x, ",
                "minimize(depth, np.random.uniform(box.lower, box.upper), ",
            ),
        ),
        ("tests/econometrics/test_estimation.py", "-k", "retry"),
    ),
    Fault(
        11,
        "A failed fit on the forecast date quietly keeps old parameters",
        (
            (
                FORECASTING + "estimated.py",
                "                if position == last:\n                    raise\n",
                "",
            ),
        ),
        ("tests/unit/test_failures.py", "-k", "gives_no_forecast or accounted_for"),
    ),
    Fault(
        12,
        "The interval uses in-sample residuals in place of past forecast errors",
        (
            (
                FORECASTING + "estimated.py",
                "    return _Walk(ends, parameters, ",
                "    parameters = [p.parameters for p in [current] if p] * len(ends)\n"
                "    return _Walk(ends, parameters, ",
            ),
            (
                FORECASTING + "models.py",
                "errors = past_errors(made.values[row], sample, ahead)",
                "one = model.forecasts(sample, [1], since=start).values[0]\n"
                "            errors = past_errors(one, sample, 1)",
            ),
        ),
        ("tests/statistical/test_coverage_estimated.py",),
    ),
    Fault(
        13,
        "The library's hill is accepted and no other is explored",
        (
            (
                ECONOMETRICS + "estimation.py",
                "        return [node for node in self.grid.peaks(self.values) "
                "if self.values[node] >= floor]",
                "        return [] if floor else []",
            ),
            (
                ECONOMETRICS + "estimation.py",
                '        "grid": not (surface.values > height + TOLERANCE).any(),',
                '        "grid": True,',
            ),
        ),
        ("tests/econometrics/test_estimation.py", "-k", "lower_hill or planted or requirement"),
    ),
    Fault(
        14,
        "A past date uses earlier parameters, and this is not recorded",
        (
            (
                FORECASTING + "estimated.py",
                "            carried.append(position)\n",
                "            pass\n",
            ),
        ),
        ("tests/unit/test_failures.py", "-k", "record_equals or accounted_for"),
    ),
    Fault(
        15,
        "A grid peak beside the answer so far is taken for the same hill, and not climbed",
        (
            (
                ECONOMETRICS + "estimation.py",
                "        top = refine(f, surface.start(node), box)\n",
                "        near = np.abs(surface.start(node) - x) < 0.1\n"
                "        place = surface.start(node)\n"
                "        top = (x, height) if near.all() else refine(f, place, box)\n",
            ),
        ),
        ("tests/econometrics/test_estimation.py", "-k", "side_by_side"),
    ),
    Fault(
        16,
        "A peak on a limit is climbed freely, and never along the limit",
        (
            (
                ECONOMETRICS + "estimation.py",
                "            starts.append(along[0])\n",
                "            pass\n",
            ),
        ),
        ("tests/econometrics/test_estimation.py", "-k", "side_by_side"),
    ),
)


def copy_of_the_code(folder: Path) -> None:
    """Copy what the tests need. Nothing downloaded is included."""
    for part in PARTS:
        source = ROOT / part
        if source.is_dir():
            shutil.copytree(source, folder / part, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy(source, folder / part)


def run(fault: Fault | None, checks: tuple[str, ...]) -> tuple[bool, str]:
    """Run checks on a copy, with the fault in place. Return whether they passed, and the output."""
    with TemporaryDirectory() as place:
        folder = Path(place)
        copy_of_the_code(folder)
        for name, old, new in fault.changes if fault else ():
            text = (folder / name).read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise ValueError(f"the text to replace is not in {name} exactly once: {old}")
            (folder / name).write_text(text.replace(old, new), encoding="utf-8")
        python = Path(sys.executable)
        pytest = (str(python), "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider")
        whole = checks == ("lint-imports",)
        command = (str(python.with_name("lint-imports")),) if whole else (*pytest, *checks)
        done = subprocess.run(  # noqa: S603 - the commands are written above
            command,
            cwd=folder,
            env={**os.environ, "PYTHONPATH": f"{folder / 'src'}{os.pathsep}{folder}"},
            capture_output=True,
            text=True,
            check=False,
        )
    # 1 is a failed check. Anything else would mean that the check itself did not run.
    if done.returncode not in {0, 1}:
        raise RuntimeError(done.stdout + done.stderr)
    return done.returncode == 0, done.stdout


def failure(output: str) -> str:
    """Return which test failed and why, so that an unrelated error cannot pass for a catch."""
    for line in output.splitlines():
        if line.startswith("FAILED "):
            return line.removeprefix("FAILED ").strip()
    broken = [line for line in output.splitlines() if line.endswith("BROKEN")]
    return broken[0].strip() if broken else ""


def results(side_by_side: int = 4) -> Iterator[tuple[Fault, bool, str]]:
    """Yield each fault, whether its check caught it, and what the check said.

    Each check is first run without any fault, where it must pass.
    """
    checks = sorted({fault.caught_by for fault in FAULTS})
    with ThreadPoolExecutor(side_by_side) as pool:
        for passed, output in pool.map(lambda c: run(None, c), checks):
            if not passed:
                raise RuntimeError(f"a check fails before any fault is planted:\n{output}")
        for fault, (passed, output) in zip(
            FAULTS, pool.map(lambda f: run(f, f.caught_by), FAULTS), strict=True
        ):
            yield fault, not passed, failure(output)


if __name__ == "__main__":
    caught = 0
    for fault, noticed, why in results():
        caught += noticed
        print(f"{'caught' if noticed else 'MISSED'}  {fault.number:>2}  {fault.name}\n    {why}")
    print(f"{caught} of {len(FAULTS)} faults were caught.")
    sys.exit(caught != len(FAULTS))
