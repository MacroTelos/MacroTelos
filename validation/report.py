"""Turn the saved results of the full validation run into validation/REPORT.md.

    uv run python -m validation.report

Each criterion is judged here from the saved numbers, against the limits approved before the build.
A criterion that cannot be judged on one computer says so.
"""

import json
import platform
import sys
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from importlib.metadata import distributions
from typing import Any

from macrotelos import __version__
from validation.judge import (
    MOST_FORECAST_GAP,
    MOST_FORMULA_GAP,
    MOST_PARAMETER_GAP,
    MOST_SHORT,
)
from validation.run import PARTS, RESULTS, ROOT

REPORT = ROOT / "validation" / "REPORT.md"
Row = dict[str, Any]
NAMES = {"airline": "Airline", "arma": "ARMA(1,1)", "damped": "Damped trend"}
KIND_WORDS = {"8 short": "8(a), shortest past sample", "8": "8(a)", "5": "5"}


@dataclass(frozen=True)
class Verdict:
    """The result of one criterion. `met` is None if it cannot be judged from this run."""

    met: bool | None
    evidence: str


def table(head: Sequence[str], rows: Iterable[Sequence[object]]) -> str:
    lines = [head, ["---"] * len(head), *rows]
    return "\n".join("| " + " | ".join(str(c) for c in line) + " |" for line in lines) + "\n"


def small(number: float) -> str:
    return f"{number:.1e}"


class Run:
    """The saved results of every part, which must all come from one commit."""

    def __init__(self) -> None:
        self.parts: dict[str, Row] = {}
        for name in PARTS:
            path = RESULTS / f"{name}.json"
            if path.exists():
                self.parts[name] = json.loads(path.read_text(encoding="utf-8"))
        missing = set(PARTS) - set(self.parts) - {"stored"}
        if missing:
            raise SystemExit(f"These parts have not been run: {', '.join(sorted(missing))}")
        commits = {part["commit"] for part in self.parts.values()}
        if len(commits) != 1:
            raise SystemExit("The parts come from different commits. Run them again.")
        self.commit = commits.pop()

    def __getitem__(self, name: str) -> list[Row]:
        found: list[Row] = self.parts[name]["results"]
        return found

    def tests(self, *names: str) -> tuple[bool, str]:
        """Say whether every test whose name holds one of `names` passed, and how many there are."""
        cases = [c for c in self["suite"][0]["cases"] if any(n in c["name"] for n in names)]
        passed = sum(c["passed"] for c in cases)
        return bool(cases) and passed == len(cases), f"{passed} of {len(cases)} tests passed"


# Each criterion


def lag_verdicts(run: Run) -> tuple[Verdict, Verdict, Verdict]:
    library = [r for r in run["lags"] if r["what"] == "library"]
    gap, same = max(r["gap"] for r in library), sum(r["ours"] == r["library"] for r in library)
    shares = {
        setting: sum(r["lag"] == 2 for r in run["lags"] if (r["what"], r["setting"]) == which) / n
        for setting in ("clear", "long", "weak")
        for which, n in [(("truth", setting), _count(run["lags"], "truth", setting))]
    }
    return (
        Verdict(gap <= 1e-6, f"Largest difference {small(gap)}, over {len(library):,} series"),
        Verdict(same == len(library), f"{same:,} of {len(library):,} lags are the same"),
        Verdict(
            min(shares["clear"], shares["long"]) >= 0.9,
            f"{shares['clear']:.1%} and {shares['long']:.1%}. The weak setting, reported only: "
            f"{shares['weak']:.1%}",
        ),
    )


def _count(rows: list[Row], what: str, setting: str) -> int:
    return sum((r["what"], r["setting"]) == (what, setting) for r in rows)


def histories(run: Run) -> Verdict:
    rows = run["histories"]
    made, changed = sum(r["made"] for r in rows), sum(r["changed"] for r in rows)
    fine, text = run.tests("test_every_past_forecast_equals_the_one_from_an_edition_cut_there")
    return Verdict(
        changed == 0 and made > 0 and fine,
        f"{changed} of {made:,} forecasts changed, over {len(rows):,} histories. "
        f"Position test at every past date: {text}",
    )


def aggregate(run: Run) -> Verdict:
    shares = {}
    for kind in NAMES:
        rows = [r for r in run["fits"] if r["criterion"] == "5" and r["kind"] == kind]
        shares[kind] = sum(r["converged"] and not r["faults"] for r in rows) / len(rows)
    text = ", ".join(f"{NAMES[k]} {share:.1%}" for k, share in shares.items())
    return Verdict(min(shares.values()) >= 0.99, f"{text}, of 200 series each")


def fit_groups(run: Run) -> dict[tuple[str, int, str], list[Row]]:
    groups: dict[tuple[str, int, str], list[Row]] = defaultdict(list)
    for r in run["fits"]:
        groups[r["kind"], r["length"], r["criterion"]].append(r)
    return dict(sorted(groups.items()))


def failures(run: Run) -> Verdict:
    groups = {k: rows for k, rows in fit_groups(run).items() if k[2] != "5"}
    worst = max(sum(not r["converged"] for r in rows) / len(rows) for rows in groups.values())
    done = [r for r in run["fits"] if r["converged"]]
    wrong = sum(bool(r["faults"]) for r in done)
    failed = len(run["fits"]) - len(done)
    close = [c for r in run["close"] for c in r["cases"] if c["converged"]]
    wrong_close = sum(bool(c["faults"]) for c in close)
    return Verdict(
        worst <= 0.01 and wrong + wrong_close == 0,
        f"(a) {failed} of {len(run['fits']):,} fits failed. The worst group: {worst:.1%}. "
        f"(b) {wrong} of {len(done):,} converged fits break a requirement, and {wrong_close} of "
        f"{len(close):,} with two hills side by side",
    )


def units(run: Run) -> Verdict:
    gaps = [r["gap"] for r in run["units"]]
    known = [g for g in gaps if g is not None]
    over = sum(g is None or g > 1e-4 for g in gaps)
    return Verdict(
        over == 0, f"{over} of {len(gaps):,} series over the limit. Largest {small(max(known))}"
    )


def coverage_rows(run: Run) -> list[Row]:
    sums: dict[tuple[Any, ...], Counter[str]] = defaultdict(Counter)
    for r in run["coverage"]:
        key = (not r["judged"], r["model"], r["measure"], r["length"], r["steps"])
        sums[key].update({k: r[k] for k in ("draws", "held_80", "held_95")})
        sums[key]["refused"] += sum(r["refused"].values())
    out = []
    for (reported, model, measure, length, steps), n in sorted(sums.items()):
        share = {
            level: 100 * n[f"held_{level}"] / (n["draws"] - n["refused"]) for level in (80, 95)
        }
        fine = 78 <= share[80] <= 82 and 94 <= share[95] <= 96
        out.append(
            {"judged": not reported, "model": model, "measure": measure, "length": length}
            | {"steps": steps, "draws": n["draws"], "refused": n["refused"], "fine": fine}
            | {"80": share[80], "95": share[95]}
        )
    return out


def coverage(run: Run) -> Verdict:
    rows = [r for r in coverage_rows(run) if r["judged"]]
    inside = sum(r["fine"] and r["refused"] == 0 for r in rows)
    enough = min(r["draws"] for r in rows) >= 5000
    return Verdict(inside == len(rows) and enough, f"{inside} of {len(rows)} cases within limits")


def planted_faults(run: Run) -> Verdict:
    found = run["faults"][0]["faults"]
    caught = sum(f["caught"] for f in found)
    return Verdict(caught == len(found) >= 14, f"{caught} of {len(found)} caught")


def totals(counts: Row) -> Counter[str]:
    total: Counter[str] = Counter()
    for one in counts.values():
        total.update(one)
    return total


def three_ways(counts: Row) -> tuple[int, int, int]:
    """Count the forecasts made, those whose own estimate failed, and those never tried."""
    n = totals(counts)
    failed = sum(v for k, v in n.items() if k.startswith("reason: ") and "converge" in k)
    return n["made"], failed, n["not_made"] - failed


def recorded(run: Run) -> Verdict:
    one = run["repeat"][0]
    made, failed, never = three_ways(one["counts"])
    adds_up = made + failed + never == one["planned"]
    fine, text = run.tests("test_failures")
    words = (
        f"Artificial: {made} made + {failed} failed + {never} not run = {one['planned']} planned. "
        f"Planted failures: {text}"
    )
    if "stored" not in run.parts:
        return Verdict(None if adds_up and fine else False, words + ". Real data: not run yet")
    real = run["stored"][0]
    made, failed, never = three_ways(real["counts"])
    words += f". Real: {made:,} made + {failed} failed + {never} not run = {real['planned']:,}"
    return Verdict(adds_up and fine and made + failed + never == real["planned"], words)


def repeated(run: Run) -> Verdict:
    files = {(r["sha256"], r["bytes"]) for r in run["repeat"]}
    fine, text = run.tests("test_the_same_series_gives_the_same_estimate_to_the_last_digit")
    ways = " and ".join(str(r["processes"]) for r in run["repeat"])
    return Verdict(
        len(files) == 1 and fine,
        f"{len(files)} different file(s) with {ways} process(es). Same estimate twice: {text}",
    )


def planted_checks(run: Run) -> Verdict:
    trials = [t for r in run["planted"] for t in r["trials"]]
    short = [t for t in trials if t["short"] > MOST_SHORT]
    missed = sum(not t["caught_by"] for t in short)
    left = sum(t["short_after"] > MOST_SHORT for t in short)
    correct = [t for t in trials if t["kind"] == "nothing planted"]
    refused = sum(bool(t["caught_by"]) for t in correct)
    return Verdict(
        missed == 0 and refused <= 0.01 * len(correct),
        f"{len(short) - missed:,} of {len(short):,} caught, and {len(short) - left:,} put right by "
        f"the procedure. {refused} of {len(correct)} correct estimates refused",
    )


def unchanged(run: Run) -> Verdict:
    fine, text = run.tests("test_forecast_numbers::test_forecasts_match", "a_file_from_step_2a")
    words = f"Reference file, and opening an old file: {text}"
    if "stored" not in run.parts:
        return Verdict(None if fine else False, words + ". Stored forecasts: not compared yet")
    real = run["stored"][0]
    same, count = real["benchmarks_unchanged"], real["benchmarks"]
    return Verdict(fine and same == count, words + f". Stored: {same:,} of {count:,} the same")


def by_tests(*names: str) -> Callable[[Run], Verdict]:
    def verdict(run: Run) -> Verdict:
        fine, text = run.tests(*names)
        return Verdict(fine, text)

    return verdict


def code_checks(run: Run) -> Verdict:
    suite = run["suite"][0]
    names = ("lint", "format", "types", "imports", "tests", "audit")
    failed = [name for name in names if not suite[name]]
    count = len(suite["cases"])
    return Verdict(
        not failed and suite["coverage"] >= 90,
        f"Failed: {', '.join(failed) or 'none'}. {count} tests, coverage {suite['coverage']:.1f}%",
    )


def criteria(run: Run) -> list[tuple[str, str, Verdict]]:
    one, two, three = lag_verdicts(run)
    other_computers = Verdict(
        None, "One computer cannot show this. GitHub's checks compare the numbers on all three"
    )
    return [
        ("1", "AR coefficients match the library within 1e-6", one),
        ("2", "The BIC lag equals the library's in all 1,200 series", two),
        ("3", "BIC finds the true lag in at least 90% of 1,000 series, in two settings", three),
        ("4", "Nothing published later changes a forecast, or a past position", histories(run)),
        ("5", "At least 99% of fits converge and meet R1 to R4. A failure counts", aggregate(run)),
        (
            "6",
            "Forecasts, Ljung–Box and forecast variances match the library within 1e-10",
            by_tests("forecasts_match_the_library", "test_diagnostics")(run),
        ),
        ("7", "Log and 100 x log units give the same parameters within 1e-4", units(run)),
        ("8", "(a) At most 1% of fits fail. (b) No converged fit breaks R1 to R4", failures(run)),
        ("9", "Running again gives an identical file, byte for byte", repeated(run)),
        (
            "10",
            "The forecast is the same for every refitting schedule, and past errors equal plain "
            "refitting at every date",
            by_tests("test_the_schedule_never", "test_past_errors_equal_a_plain_fit")(run),
        ),
        ("11", "80% intervals hold 78–82% and 95% intervals 94–96%, 500 figures", coverage(run)),
        ("12", "Every planted fault is caught", planted_faults(run)),
        ("13", "Every failure is recorded, at its exact date", recorded(run)),
        ("14", "Results agree within 5e-7 on three kinds of computer", other_computers),
        (
            "15",
            "No accuracy on real data",
            Verdict(True, "No part of this run compares a real forecast with an outcome"),
        ),
        ("16", "Types, lint, import rules, coverage, no network, audit", code_checks(run)),
        ("17", "Every planted silent failure is caught", planted_checks(run)),
        (
            "18",
            "Step 2A's reference numbers and stored files are unchanged",
            unchanged(run),
        ),
    ]


# Sections of the report


def fits_section(run: Run) -> str:
    rows = []
    for (kind, length, criterion), found in fit_groups(run).items():
        done = [r for r in found if r["converged"]]
        rows.append(
            [NAMES[kind], length, KIND_WORDS[criterion], f"{len(found):,}"]
            + [len(found) - len(done), sum(r["retried"] for r in found)]
            + [sum(r[k] for r in done) for k in ("at_limit", "weakly_identified")]
            + [sum((r["library_shortfall"] or 0) > MOST_SHORT for r in done)]
            + [small(max(r["short"] for r in done)), small(max(r["formula_gap"] for r in done))]
            + [small(max(r["parameter_gap"] for r in done if not r["weakly_identified"]))]
            + [small(max(r["forecast_gap"] for r in done))]
        )
    head = ["Model", "Figures", "Criterion", "Series", "Failed", "Retried", "At a limit", "Weak"]
    head += ["Library short", "R1", "R2", "R3", "R4"]
    limits = (MOST_SHORT, MOST_FORMULA_GAP, MOST_PARAMETER_GAP, MOST_FORECAST_GAP)
    return (
        table(head, rows)
        + f"""
- **Failed** fits are never used. **Retried** counts every fit that needed the second method.
- **Library short** counts series where the library's own answer missed more than 1e-6 of
  log-likelihood. The procedure put these right.
- **R1 to R4** are the worst values found, against limits of {limits[0]:g}, {limits[1]:g},
  {limits[2]:g} and {limits[3]:g}. R3 leaves out weakly identified fits, as approved.
- **A rule was clarified after results were seen.** In the first full run, 3 of the 5,200 fits
  broke R3. All were damped-trend fits to 60 figures with alpha at zero. The ratio of beta to
  alpha then changes nothing, but the label missed it, because that ratio was at a limit too.
  Such fits are now labelled weakly identified, so R3 leaves them out. The project owner approved
  this. No limit, estimate or forecast changed, and R1, R2 and R4 still apply to these fits.
"""
    )


def close_section(run: Run) -> str:
    groups = [
        ("natural", kind, f"{name}, past dates of ordinary series") for kind, name in NAMES.items()
    ]
    groups.append(("varied", "damped", "Damped trend, small changes to the series that was found"))
    rows = []
    for what, kind, name in groups:
        found = [r for r in run["close"] if (r["what"], r["kind"]) == (what, kind)]
        cases = [c for r in found for c in r["cases"]]
        done = [c for c in cases if c["converged"]]
        rows.append(
            [name, len(found), f"{sum(r['looked'] for r in found):,}", len(cases)]
            + [sum(c["second_top_lower_by"] > 0 for c in cases), len(cases) - len(done)]
            + [sum(c["retried"] for c in done), sum(bool(c["faults"]) for c in done)]
            + [small(max(c[k] for c in done)) if done else "–" for k in ("short", "forecast_gap")]
        )
    head = ["Source", "Series", "Samples looked at", "Judged", "With two close tops", "Failed"]
    head += ["Retried", "Break a requirement", "R1", "R4"]
    return """**This part was added after results were seen.** The second full run met criteria 8
and 17. But a comparison outside the approved tests, made to check the coverage shortcut, found a
damped-trend fit that was 0.00086 of log-likelihood short, and nothing had refused it. The
procedure left out any grid peak beside its answer so far, and took it for the same hill. There it
was a second hill, and the higher one.

The procedure now climbs from every peak within 2 points of the best, and also along a limit from
any peak that lies on one. The project owner approved the correction. No limit changed.

So this part looks for samples where two tops lie close together, and gives each one to the
independent reference. A requirement broken here also fails criterion 8(b).

""" + table(head, rows)


def hard_cases(run: Run) -> str:
    """List every fit that failed, was retried, broke a requirement or had an odd reference."""
    lines = []
    for r in run["fits"]:
        notes = [name for name in ("retried", "reference_short") if r[name]]
        notes += [] if r["converged"] else ["failed"]
        notes += [f"breaks: {name}" for name in r["faults"]]
        if r["weakly_identified"] and r["parameter_gap"] > MOST_PARAMETER_GAP:
            notes.append(f"weakly identified, parameters differ by {small(r['parameter_gap'])}")
        if notes:
            what = f"{NAMES[r['kind']]} {tuple(r['setting'])}, {r['tails']}, {r['length']} figures"
            lines.append([what, r["seed"], "; ".join(notes).replace("_", " ")])
    if not lines:
        return "None.\n"
    return f"{len(lines)} in all.\n\n" + table(["Series", "Seed", "What was noted"], lines)


def planted_section(run: Run) -> str:
    kinds: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for r in run["planted"]:
        for t in r["trials"]:
            kinds[NAMES[r["kind"]], t["kind"]].append(t)
    rows = []
    for (model, kind), trials in kinds.items():
        short = [t for t in trials if t["short"] > MOST_SHORT]
        caught, fixed = (
            sum(bool(t["caught_by"]) for t in short),
            sum(t["short_after"] <= MOST_SHORT for t in short),
        )
        refused = sum(bool(t["caught_by"]) for t in trials) if kind == "nothing planted" else "–"
        rows.append([model, kind, len(trials), len(short), caught, fixed, refused])
    head = ["Model", "Planted", "Trials", "Short by over 1e-6", "Caught", "Put right", "Refused"]
    return table(head, rows)


def coverage_section(run: Run) -> str:
    rows = []
    for r in coverage_rows(run):
        state = ("yes" if r["fine"] else "**no**") + ("" if r["judged"] else ", reported only")
        held = [f"{r['80']:.1f}%", f"{r['95']:.1f}%"]
        rows.append([r["model"], r["measure"], r["length"], r["steps"], f"{r['draws']:,}", *held])
        rows[-1] += [r["refused"], state]
    head = ["Model", "Target", "Figures", "Steps", "Draws", "80%", "95%", "Refused", "In limits"]
    ways = run["ways"]
    past, interval = (max(r[k] for r in ways) for k in ("past_forecast", "interval"))
    same = sum(r["same_held"] for r in ways)
    return (
        table(head, rows)
        + f"""
Fitting every past date through the library would take about 60 hours of computer time for the
airline model alone. So these draws estimate all past dates in one sweep, with our own likelihood
(validation/fast.py). On {len(ways)} other series, both ways were run. The largest
difference in a past forecast was {small(past)}, and in an interval {small(interval)} of its width.
The same intervals held the truth in {same} of {len(ways)}.
"""
    )


def counts_section(counts: Row) -> str:
    keys = ["made", "not_made", "at_limit", "weakly_identified", "retried", "past fits"]
    keys += ["past fits retried", "past dates refits_failed", "past dates carried"]
    keys += ["past dates unfitted"]
    names = ["Made", "Not made", "At a limit", "Weak", "Retried", "Past fits", "Past retried"]
    names += ["Past failed", "Past dates on earlier parameters", "Past dates with none"]
    rows = [[name, *(f"{one.get(k, 0):,}" for k in keys)] for name, one in counts.items()]
    reasons = sorted(
        {(name, k, n) for name, one in counts.items() for k, n in one.items() if "reason: " in k}
    )
    text = table(["Model and target", *names], rows)
    if reasons:
        text += "\n" + table(
            ["Model and target", "Why no forecast was made", "Forecasts"],
            [[name, k.removeprefix("reason: "), n] for name, k, n in reasons],
        )
    return text


def versions() -> str:
    found = sorted(
        {(d.metadata["Name"].lower(), d.version) for d in distributions() if d.metadata["Name"]}
    )
    return table(["Package", "Version"], [f for f in found if f[0] != "macrotelos"])


def write(run: Run) -> str:
    judged = criteria(run)
    states = Counter(v.met for _, _, v in judged)
    words = {True: "Met", False: "**Not met**", None: "Not judged here"}
    parts = run.parts.values()
    fits = run["fits"]
    seconds = sum(p["seconds"] for p in parts)
    config = {name: p["configuration"] for name, p in run.parts.items() if p["configuration"]}
    sections = [
        f"""# Validation report: the models that estimate

This file is written by a program, from one run on **artificial data only**. It says whether the
software does what the methodology says. It says nothing about how well any model forecasts a real
economy, and holds no real figure.

**{states[True]} of {len(judged)} criteria met, {states[False]} not met, {states[None]} not judged
from this run.** They were approved before the models were built.
""",
        "## Source and computer\n\n"
        + table(
            ["", ""],
            [
                ["Source commit", f"`{run.commit}`, with no uncommitted changes"],
                ["MacroTelos", __version__],
                ["Python", f"{platform.python_implementation()} {platform.python_version()}"],
                ["Operating system", f"{platform.system()} {platform.release()}"],
                ["Processor type", platform.machine()],
                ["Run", f"{min(p['started'] for p in parts)} (UTC), {seconds / 3600:.1f} hours"],
                ["Fits judged", f"{len(fits):,}"],
                ["Failed", sum(not r["converged"] for r in fits)],
                ["Retried", sum(r["retried"] for r in fits)],
            ],
        ),
        "## Criteria\n\n"
        + table(
            ["#", "Criterion", "Result", "Evidence"],
            [[n, what, words[v.met], v.evidence] for n, what, v in judged],
        ),
        "## Fits against the reference (criteria 5 and 8)\n\n" + fits_section(run),
        "### Every fit with something to note\n\n" + hard_cases(run),
        "## Two hills side by side\n\n" + close_section(run),
        "## Planted silent failures (criterion 17)\n\n" + planted_section(run),
        "## Interval coverage (criterion 11)\n\n" + coverage_section(run),
        "## Planted faults in the code (criterion 12)\n\n"
        + table(
            ["#", "Fault", "Caught", "By"],
            [
                [f["number"], f["name"], "yes" if f["caught"] else "**no**", f"`{_test(f['by'])}`"]
                for f in run["faults"][0]["faults"]
            ],
        ),
        "## Forecasts from the artificial economy (criteria 9 and 13)\n\n"
        + counts_section(run["repeat"][0]["counts"]),
    ]
    if "stored" in run.parts:
        real = run["stored"][0]
        sections.append(
            f"""## Forecasts from real data: counts only (criterion 13)

{real["stored"]:,} stored forecasts, for {real["dates"]} dates from {real["first"]} to
{real["last"]}. None has been compared with an outcome.

"""
            + counts_section(real["counts"])
        )
    sections += [
        "## Time taken\n\n"
        + table(
            ["Part", "Jobs", "Processes", "Seconds"],
            [
                [name, f"{len(p['results']):,}", p["processes"], f"{p['seconds']:,.0f}"]
                for name, p in run.parts.items()
            ],
        ),
        "## Settings and seeds\n\nEverything below was fixed before the run. No seed was used in "
        "design.\n\n```json\n" + json.dumps(config, indent=1) + "\n```\n",
        "## Run it again\n\n```bash\n"
        f"git checkout {run.commit}\nuv sync --locked\nuv run python -m validation.run\n"
        "uv run python -m validation.report\n```\n\nThe numbers should be the same on the same "
        "kind of computer, apart from the times. The part `stored` needs the real data, and is "
        "left out unless named.\n",
        "## Versions\n\n<details>\n<summary>Every installed package</summary>\n\n"
        + versions()
        + "\n</details>\n",
    ]
    return "\n".join(sections)


def _test(text: str) -> str:
    """Keep the name of the failed test, without its reason, which can hold a folder name."""
    return text.split(" - ", maxsplit=1)[0]


if __name__ == "__main__":
    run = Run()
    REPORT.write_text(write(run), encoding="utf-8")
    failed = [n for n, _, v in criteria(run) if v.met is False]
    print(f"Written to validation/REPORT.md. Not met: {', '.join(failed) or 'none'}")
    sys.exit(bool(failed))
