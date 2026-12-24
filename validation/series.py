"""Artificial series with known parameters. No real figure is used or imitated here.

Several settings are awkward on purpose: their best estimate lies at a limit, or their parameters
cannot be told apart. The settings were fixed before the models were built.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from macrotelos.core.periods import Measure
from macrotelos.econometrics.search import Floats
from macrotelos.forecasting.sample import Sample

Kind = Literal["airline", "arma", "damped"]
Tails = Literal["normal", "heavy"]
SETTINGS: dict[Kind, tuple[tuple[float, ...], ...]] = {
    # theta and seasonal theta. The empty one is a random walk with a fixed seasonal pattern.
    "airline": ((-0.4, -0.6), (-0.2, -0.9), (0.3, -0.3), (-0.8, -0.95), ()),
    # phi and theta
    "arma": ((0.5, 0.2), (0.9, -0.8), (0.0, 0.0), (0.3, 0.0), (-0.4, 0.3)),
    # alpha, beta and the damping
    "damped": ((1, 0, 0.9), (0.9, 0.3, 0.9), (0.6, 0.2, 0.95), (0.8, 0.8, 0.85), (0.3, 0.1, 0.9)),
}
WARM_UP = 100


@dataclass(frozen=True)
class Recipe:
    """Everything needed to make one series again. The same recipe always gives the same figures."""

    kind: Kind
    setting: tuple[float, ...]
    tails: Tails
    length: int
    seed: tuple[int, ...]

    def make(self) -> Floats:
        random = np.random.default_rng([*self.seed, self.length])
        shocks = draw(random, self.length + WARM_UP, self.tails)
        if self.kind == "airline":
            return airline(shocks, self.setting) if self.setting else fixed_season(shocks)
        return (arma if self.kind == "arma" else damped)(shocks, self.setting)


def recipes(kind: Kind, length: int, count: int, seed: int) -> list[Recipe]:
    """List `count` series: equal shares of every setting, and half of each with heavy tails."""
    tails: tuple[Tails, ...] = ("normal", "heavy")
    cases = [(setting, tail) for tail in tails for setting in SETTINGS[kind]]
    return [Recipe(kind, *cases[i % len(cases)], length, (seed, i)) for i in range(count)]


def draw(random: np.random.Generator, n: int, tails: Tails) -> Floats:
    """Draw shocks with variance 1, either normal or Student-t with 5 degrees of freedom."""
    if tails == "normal":
        return random.standard_normal(n)
    return np.asarray(random.standard_t(5, n) * np.sqrt(3 / 5))


def airline(shocks: Floats, setting: tuple[float, ...], size: float = 0.3) -> Floats:
    """Make 100 x log prices from the airline model, with a steady rise of 0.2 a month."""
    theta, seasonal = setting
    e = size * shocks
    x = np.zeros(len(e))
    for t in range(13, len(e)):
        x[t] = x[t - 1] + x[t - 12] - x[t - 13]
        x[t] += e[t] + theta * e[t - 1] + seasonal * e[t - 12] + theta * seasonal * e[t - 13]
    return np.asarray(460 + x[WARM_UP:] - x[WARM_UP] + 0.2 * np.arange(len(e) - WARM_UP))


def fixed_season(shocks: Floats, size: float = 0.3) -> Floats:
    """Make 100 x log prices as a random walk with a seasonal pattern that never changes."""
    months = np.arange(len(shocks) - WARM_UP)
    change = 0.2 + 0.4 * np.sin(2 * np.pi * months / 12) + size * shocks[WARM_UP:]
    return np.asarray(460 + np.cumsum(change))


def arma(shocks: Floats, setting: tuple[float, ...], size: float = 0.6) -> Floats:
    """Make quarterly growth around a mean of 0.5."""
    phi, theta = setting
    e = size * shocks
    x = np.zeros(len(e))
    for t in range(1, len(e)):
        x[t] = phi * x[t - 1] + e[t] + theta * e[t - 1]
    return np.asarray(0.5 + x[WARM_UP:])


def damped(shocks: Floats, setting: tuple[float, ...], size: float = 0.15) -> Floats:
    """Make a rate that starts at 20 with no trend, from damped-trend smoothing."""
    alpha, beta, damping = setting
    level, trend, out = 20.0, 0.0, []
    for e in size * shocks[WARM_UP:]:
        forecast = level + damping * trend
        out.append(forecast + e)
        level = forecast + alpha * e
        trend = damping * trend + alpha * beta * e
    return np.array(out)


def published(measure: Measure, length: int, seed: int) -> Sample:
    """Make published figures: output, a price index, or a jobless rate near 20."""
    if measure == "level":
        growth = Recipe("arma", (0.5, 0.2), "normal", length - 1, (61, seed)).make()
        figures = np.exp(np.cumsum([1200, *growth]) / 100)
        return Sample(measure, pd.Period("1970Q1", "Q"), figures)
    first = pd.Period("1990-04", "M")
    if measure == "index":
        prices = Recipe("airline", (-0.4, -0.6), "normal", length, (62, seed)).make()
        return Sample(measure, first, np.exp(prices / 100))
    rate = Recipe("damped", (0.9, 0.3, 0.9), "normal", length, (63, seed)).make()
    return Sample(measure, first, rate)
