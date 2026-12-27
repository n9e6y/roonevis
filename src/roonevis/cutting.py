"""Where to cut a recording into pieces. Pure functions: numbers in, numbers out.

Promise: the pieces cover the recording from 0 to its end, with no gap and no overlap.
Loudness decides where to cut. It never decides that something is not worth hearing.
"""

import numpy as np

from .audio import FRAME
from .tuning import Tuning

SHORTEST_PAUSE = 0.1
LEAST_CONTRAST = 6.0  # decibels between quiet and loud before we believe in "pauses"


def _runs(quiet: np.ndarray) -> list[tuple[int, int]]:
    edges = np.flatnonzero(np.diff(np.concatenate(([0], quiet.astype(np.int8), [0]))))
    return list(zip(edges[::2], edges[1::2]))


def best_cut(levels: np.ndarray, start: float, tuning: Tuning) -> float:
    """The middle of the longest pause in reach, or else the quietest tenth of a second."""
    first = round((start + tuning.core_min) / FRAME)
    last = round((start + tuning.core_max) / FRAME)
    around = levels[round(start / FRAME) : last]
    reach = levels[first:last]

    low, high = np.percentile(around, [10, 90])
    if high - low >= LEAST_CONTRAST:
        runs = _runs(reach < low + 0.3 * (high - low))
        if runs:
            a, b = max(runs, key=lambda run: run[1] - run[0])
            if (b - a) * FRAME >= SHORTEST_PAUSE:
                return (first + (a + b) / 2) * FRAME

    width = round(0.1 / FRAME)
    smooth = np.convolve(reach, np.ones(width) / width, mode="valid")
    return (first + int(np.argmin(smooth)) + width / 2) * FRAME


def plan(levels: np.ndarray, duration: float, tuning: Tuning) -> list[tuple[float, float]]:
    cuts = [0.0]
    while duration - cuts[-1] > tuning.core_max:
        cuts.append(round(best_cut(levels, cuts[-1], tuning), 3))
    cuts.append(duration)
    return list(zip(cuts, cuts[1:]))
