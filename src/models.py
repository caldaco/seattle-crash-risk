"""The five ways of ranking streets. Each returns a score per mile: higher = treat first."""
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

from src.config import HISTORY_YEARS, SEED

FEATURES = [
    "class_rank", "speed_limit", "surface_width_ft", "slope_pct", "one_way", "miles",
    "injury_1y_per_mile", "injury_5y_per_mile", "ped_bike_5y_per_mile",
    "all_crashes_5y_per_mile", "neighbor_injury_5y_per_mile",
]
ROAD_ATTRIBUTES = ["class_rank", "speed_limit", "surface_width_ft", "slope_pct", "one_way"]
# Set once, before looking at any test result, and not tuned afterwards.
GBM_PARAMS = dict(loss="poisson", learning_rate=0.05, max_iter=200, max_leaf_nodes=15,
                  min_samples_leaf=200, l2_regularization=1.0, early_stopping=False,
                  random_state=SEED)


def gamma_poisson_rate(count, exposure, group=None):
    """Empirical Bayes crash rate.

    Assume each street's true rate comes from a gamma distribution shared by its group. The
    group's mean and spread are estimated from the data (method of moments), and each street's
    estimate becomes (alpha + count) / (beta + exposure). Short streets carry little exposure,
    so they are pulled toward the group mean. Long streets keep most of their own rate.
    """
    count, exposure = pd.Series(count, dtype=float), pd.Series(exposure, dtype=float)
    group = pd.Series(0, index=count.index) if group is None else pd.Series(group)
    out = pd.Series(index=count.index, dtype=float)
    for _, idx in group.groupby(group).groups.items():
        x, e = count[idx], exposure[idx]
        mean = x.sum() / e.sum()
        if mean == 0:
            out[idx] = 0.0
            continue
        # Spread of observed rates minus the part expected from Poisson noise alone.
        excess = (e * (x / e - mean) ** 2).sum() - (len(x) - 1) * mean
        denom = e.sum() - (e**2).sum() / e.sum()
        var = excess / denom if denom > 0 else 0.0
        if var <= 0:
            out[idx] = mean  # no more variation than chance: everyone gets the mean
            continue
        alpha, beta = mean**2 / var, mean / var
        out[idx] = (alpha + x) / (beta + e)
    return out


def add_rates(df):
    df = df.copy()
    for col in ("injury_1y", "injury_5y", "ped_bike_5y", "all_crashes_5y"):
        df[f"{col}_per_mile"] = df[col] / df.miles
    return df


def fit_gbm(train, features=FEATURES):
    """Predict crashes per mile, weighting by miles. This is the same Poisson likelihood as
    modeling counts with street length as exposure."""
    train = add_rates(train)
    return HistGradientBoostingRegressor(**GBM_PARAMS).fit(
        train[features], train.y / train.miles, sample_weight=train.miles)


def score_all(train, test):
    """Scores for one test year. `train` holds earlier target years only."""
    if len(train) and train.year.max() >= test.year.min():
        raise ValueError("training data must end before the test year")
    history_only = [f for f in FEATURES if f not in ROAD_ATTRIBUTES]
    return pd.DataFrame({
        "random": np.zeros(len(test)),  # all tied: capture_share gives the expected random result
        "last_year": test.injury_1y / test.miles,
        "five_year": test.injury_5y / test.miles,
        "empirical_bayes": gamma_poisson_rate(
            test.injury_5y, test.miles * HISTORY_YEARS, test.road_class),
        "gradient_boosting": fit_gbm(train).predict(add_rates(test)[FEATURES]),
        # Not a contender: shows how much the model relies on present-day street attributes.
        "gbm_without_road_attributes": fit_gbm(train, history_only).predict(
            add_rates(test)[history_only]),
    }, index=test.index)
