"""The capture metric, checked against cases that can be worked out by hand."""
import numpy as np
import pandas as pd
import pytest

from src.metrics import block_ids, bootstrap_capture, capture_share
from src.models import gamma_poisson_rate


def test_picks_highest_scores_first():
    # Budget is 1 of 4 miles: only the top street, which has 6 of 10 crashes.
    assert capture_share([9, 5, 1, 0], [1, 1, 1, 1], [6, 2, 1, 1], share=0.25) == pytest.approx(0.6)


def test_budget_is_miles_not_number_of_streets():
    # The top street is 3 of 4 miles, so a 1-mile budget covers a third of it.
    assert capture_share([9, 1], [3, 1], [6, 4], budget_miles=1) == pytest.approx(0.2)


def test_all_tied_scores_equal_random_selection():
    rng = np.random.default_rng(0)
    miles, crashes = rng.random(50), rng.poisson(2, 50)
    assert capture_share(np.zeros(50), miles, crashes, share=0.05) == pytest.approx(0.05)


def test_result_does_not_depend_on_row_order():
    rng = np.random.default_rng(1)
    score, miles, crashes = rng.integers(0, 5, 80), rng.random(80), rng.poisson(1, 80)
    p = rng.permutation(80)
    assert capture_share(score, miles, crashes, share=0.1) == pytest.approx(
        capture_share(score[p], miles[p], crashes[p], share=0.1))


def test_treating_everything_captures_everything():
    assert capture_share([3, 2, 2], [1, 2, 3], [1, 0, 4], share=1.0) == pytest.approx(1)


def test_bootstrap_is_centered_and_paired():
    rng = np.random.default_rng(2)
    n = 2000
    t = pd.DataFrame({"miles": rng.uniform(0.05, 0.2, n), "x": rng.uniform(0, 50_000, n),
                      "z": rng.uniform(0, 50_000, n)})
    rate = rng.gamma(0.5, 4, n)
    t["y"] = rng.poisson(rate * t.miles)
    t["good"], t["same"] = rate, rate
    draws = bootstrap_capture([t], ["good", "same"], 0.05, block_ids(t.x, t.z, 5280), 200, seed=0)
    assert np.allclose(draws[:, 0], draws[:, 1])
    assert draws[:, 0].mean() == pytest.approx(capture_share(t.good, t.miles, t.y, 0.05), abs=0.02)


def test_empirical_bayes_shrinks_short_streets_more():
    rng = np.random.default_rng(3)
    miles = np.r_[0.01, 2.0, rng.uniform(0.05, 0.5, 500)]
    count = np.r_[1.0, 200.0, rng.poisson(rng.gamma(1, 5, 500) * miles[2:])]
    rate = gamma_poisson_rate(count, miles)
    mean = count.sum() / miles.sum()
    assert mean < rate[0] < 0.5 * count[0] / miles[0]     # raw rate of 100 per mile is pulled in hard
    assert rate[1] == pytest.approx(count[1] / miles[1], rel=0.1)  # long street barely moves
