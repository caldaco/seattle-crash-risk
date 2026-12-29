"""Share of crashes captured when a fixed share of street-miles is treated."""
import numpy as np


def _prepare(score, miles, crashes):
    """Sort by score, highest first, and find runs of tied scores."""
    score = np.asarray(score, dtype=float)
    order = np.argsort(-score, kind="stable")
    ranked = score[order]
    starts = np.flatnonzero(np.r_[True, ranked[1:] != ranked[:-1]])
    return np.asarray(miles, float)[order], np.asarray(crashes, float)[order], starts, order


def _captured(miles, crashes, starts, budget_miles):
    """Crashes on the first `budget_miles` of the ranking.

    Tied streets count in proportion to the share of the tie that fits in the budget, which is
    the average over every way of breaking the tie. The same rule splits the one street that
    crosses the budget line, so every method treats exactly the same mileage.
    """
    m = np.add.reduceat(miles, starts)
    c = np.add.reduceat(crashes, starts)
    before = np.cumsum(m) - m
    with np.errstate(invalid="ignore", divide="ignore"):
        fraction = np.clip((budget_miles - before) / m, 0, 1)
    return float((c * np.where(m > 0, fraction, 0)).sum())


def capture_share(score, miles, crashes, share=None, budget_miles=None):
    """Fraction of all crashes on the top-ranked streets, up to a share of miles or a budget."""
    m, c, starts, _ = _prepare(score, miles, crashes)
    if budget_miles is None:
        budget_miles = share * m.sum()
    total = c.sum()
    return _captured(m, c, starts, budget_miles) / total if total else float("nan")


def block_ids(x, y, size_ft):
    """Label each segment with the square grid cell that holds its midpoint."""
    cells = np.stack([np.floor(np.asarray(x) / size_ft), np.floor(np.asarray(y) / size_ft)], axis=1)
    return np.unique(cells, axis=0, return_inverse=True)[1].ravel()


def bootstrap_capture(years, methods, share, blocks, n_boot, seed, target="y"):
    """Spatial block bootstrap of pooled capture.

    `years` is a list of tables with the same segments in the same order, one per test year.
    Whole blocks are drawn with replacement and the same draw is used for every method and
    year, so differences between methods are paired. In each draw the budget is `share` of the
    resampled miles. Returns an array of shape (n_boot, number of methods).
    """
    rng = np.random.default_rng(seed)
    n_blocks = blocks.max() + 1
    prepared = {(i, m): _prepare(t[m], t.miles, t[target])
                for i, t in enumerate(years) for m in methods}
    out = np.empty((n_boot, len(methods)))
    for b in range(n_boot):
        copies = np.bincount(rng.integers(0, n_blocks, n_blocks), minlength=n_blocks)[blocks]
        budget = share * (years[0].miles.to_numpy() * copies).sum()
        total = sum((t[target].to_numpy() * copies).sum() for t in years)
        for j, method in enumerate(methods):
            got = 0.0
            for i in range(len(years)):
                miles, crashes, starts, order = prepared[i, method]
                k = copies[order]
                got += _captured(miles * k, crashes * k, starts, budget)
            out[b, j] = got / total
    return out


def interval(draws):
    low, high = np.percentile(draws, [2.5, 97.5])
    return float(low), float(high)
