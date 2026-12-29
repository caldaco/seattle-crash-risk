"""Stage 3: rolling-origin backtest of five ways to pick streets."""
import json
import os
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OMP_NUM_THREADS", "2")  # several processes run at once; do not oversubscribe

import duckdb
import numpy as np
import pandas as pd

from src.config import (
    BLOCK_FT,
    DB,
    FEET_PER_MILE,
    LAST_YEAR,
    MAIN_SHARE,
    N_BOOT,
    PROCESSED,
    RESULTS,
    SEED,
    SHARES,
    TEST_YEARS,
)
from src.features import train_test
from src.metrics import block_ids, bootstrap_capture, capture_share, interval
from src.models import score_all

METHODS = ["random", "last_year", "five_year", "empirical_bayes", "gradient_boosting"]
VARIANTS = {
    "Main analysis": {},
    "Intersection crashes go only to the biggest streets": {"injury": "injury_arterial"},
    "Mid-block crashes only": {"place": "midblock"},
    "Crash date only (ignores filing delays)": {"point_in_time": False},
}
WORKERS = 4


def run_year(job):
    variant, year = job
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("LOAD spatial")
    train, test = train_test(con, year, **VARIANTS[variant])
    con.close()
    return variant, year, pd.concat([test, score_all(train, test)], axis=1)


def pooled(years, method, share, target="y"):
    got = sum(capture_share(t[method], t.miles, t[target], share) * t[target].sum() for t in years)
    return got / sum(t[target].sum() for t in years)


def _boot(job):
    years, share, size, target = job
    blocks = block_ids(years[0].mid_x, years[0].mid_y, size)
    return blocks.max() + 1, bootstrap_capture(years, METHODS, share, blocks, N_BOOT, SEED, target)


def main():
    jobs = [(v, y) for v in VARIANTS for y in TEST_YEARS]
    tables = {}
    with ProcessPoolExecutor(WORKERS) as pool:
        for variant, year, table in pool.map(run_year, jobs):
            tables[variant, year] = table
        main_years = [tables["Main analysis", y] for y in TEST_YEARS]
        pd.concat(main_years).to_parquet(PROCESSED / "predictions.parquet", index=False)

        by_year = pd.DataFrame([
            {"year": y, "method": m, "share_of_miles": s, "injury_crashes": t.y.sum(),
             "captured": capture_share(t[m], t.miles, t.y, s)}
            for y, t in zip(TEST_YEARS, main_years, strict=True) for m in METHODS for s in SHARES])
        by_year.to_csv(RESULTS / "backtest_by_year.csv", index=False)

        # Three budgets with one-mile blocks, two other block sizes, and severe crashes only.
        boots = [(main_years, s, BLOCK_FT, "y") for s in SHARES]
        boots += [(main_years, MAIN_SHARE, k * FEET_PER_MILE, "y") for k in (0.5, 2)]
        boots += [(main_years, MAIN_SHARE, BLOCK_FT, "y_severe")]
        draws = list(pool.map(_boot, boots))

    last, five = METHODS.index("last_year"), METHODS.index("five_year")
    summary, differences = [], []
    for (_, share, size, target), (n_blocks, d) in zip(boots, draws, strict=True):
        point = [pooled(main_years, m, share, target) for m in METHODS]
        label = {"target": "injury" if target == "y" else "serious_or_fatal",
                 "share_of_miles": share, "block_miles": size / FEET_PER_MILE, "blocks": n_blocks}
        for j, m in enumerate(METHODS):
            low, high = interval(d[:, j])
            summary.append({**label, "method": m, "captured": point[j], "ci_low": low, "ci_high": high})
            for ref in (last, five):
                if j > ref:
                    low, high = interval(d[:, j] - d[:, ref])
                    differences.append({**label, "method": m, "minus": METHODS[ref],
                                        "difference": point[j] - point[ref],
                                        "ci_low": low, "ci_high": high})
    summary, differences = pd.DataFrame(summary), pd.DataFrame(differences)
    summary.to_csv(RESULTS / "backtest_summary.csv", index=False)
    differences.to_csv(RESULTS / "backtest_differences.csv", index=False)

    sensitivity = pd.DataFrame([
        {"variant": v, "method": m,
         "captured": pooled([tables[v, y] for y in TEST_YEARS], m, MAIN_SHARE)}
        for v in VARIANTS for m in METHODS])
    sensitivity.to_csv(RESULTS / "sensitivity.csv", index=False)

    ablation = pd.DataFrame([
        {"method": m, "share_of_miles": s, "captured": pooled(main_years, m, s)}
        for m in ("five_year", "gbm_without_road_attributes", "gradient_boosting") for s in SHARES])
    ablation.to_csv(RESULTS / "ablation.csv", index=False)
    print(ablation.round(4).to_string(index=False))

    miles = main_years[0].miles.sum()
    (RESULTS / "backtest_setup.json").write_text(json.dumps({
        "test_years": TEST_YEARS, "last_complete_year": LAST_YEAR, "segments": len(main_years[0]),
        "miles": miles, "miles_treated_at_main_share": miles * MAIN_SHARE,
        "injury_crashes_tested": float(np.sum([t.y.sum() for t in main_years])),
        "severe_crashes_tested": float(np.sum([t.y_severe.sum() for t in main_years])),
        "bootstrap_draws": N_BOOT}, indent=2) + "\n")
    pd.set_option("display.width", 160, "display.max_columns", 20)
    print(summary.round(4).to_string(index=False))
    print(differences.round(4).to_string(index=False))
    print(sensitivity.pivot(index="variant", columns="method", values="captured")[METHODS].round(4))
    print(by_year[by_year.share_of_miles == MAIN_SHARE]
          .pivot(index="year", columns="method", values="captured")[METHODS].round(4))


if __name__ == "__main__":
    main()
