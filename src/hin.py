"""Compare our rankings with SDOT's 2024 High Injury Network at equal street mileage.

SDOT says the score uses "the past five years" of crashes but not which years. The layer was
first published in April 2024, so 2025 crashes should be later than the ones it used, but the
layer has been re-uploaded since. The comparison is therefore labeled descriptive. To keep it
even-handed, our rankings are frozen at 1 January 2024 as well.
"""
import json

import duckdb
import numpy as np
import pandas as pd

from src.config import BLOCK_FT, DB, N_BOOT, PROCESSED, RESULTS, SEED
from src.metrics import _captured, _prepare, block_ids, capture_share, interval

FROZEN = 2024  # rankings use only reports filed before 1 January 2024
METHODS = ["hin", "last_year", "five_year", "empirical_bayes", "gradient_boosting"]


def window_check(con):
    """Which five-year window reproduces SDOT's published formula best? Suggestive only."""
    rows = []
    for end in range(2020, 2026):
        d = con.execute(f"""
            SELECT h.hin_id, any_value(h.score) AS score,
                   (SELECT sum(s.miles) FROM segment_hin x JOIN segments s USING (seg_id)
                    WHERE x.hin_id = h.hin_id) AS miles,
                   round(sum(p.non_minor_crashes), 9) AS crashes, round(sum(p.injury), 9) AS injury
            FROM segment_hin h JOIN panel p USING (seg_id)
            WHERE p.crash_year BETWEEN {end - 4} AND {end} GROUP BY h.hin_id""").df().fillna(0)
        d = d[d.miles > 0.25]
        raw = 0.5 * d.crashes + 0.5 * d.injury
        rows.append({"window": f"{end - 4}-{end}", "corridors": len(d),
                     "spearman_with_total": raw.corr(d.score, method="spearman"),
                     "spearman_with_per_mile": (raw / d.miles).corr(d.score, method="spearman")})
    return pd.DataFrame(rows)


def bootstrap(table, target, on_hin, blocks):
    """Paired block bootstrap. Each draw gives every method the resampled network's mileage."""
    rng = np.random.default_rng(SEED)
    n = blocks.max() + 1
    y, miles = table[target].to_numpy(), table.miles.to_numpy()
    prepared = [_prepare(table[m], miles, y) for m in METHODS]
    out = np.empty((N_BOOT, len(METHODS)))
    for b in range(N_BOOT):
        k = np.bincount(rng.integers(0, n, n), minlength=n)[blocks]
        budget = (miles * k)[on_hin].sum()
        for j, (m, c, starts, order) in enumerate(prepared):
            out[b, j] = _captured(m * k[order], c * k[order], starts, budget) / (y * k).sum()
    return out


def main():
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("LOAD spatial")
    windows = window_check(con)
    windows.to_csv(RESULTS / "hin_window_check.csv", index=False)

    pred = pd.read_parquet(PROCESSED / "predictions.parquet")
    table = pred[pred.year == FROZEN].rename(columns={"y": "y_2024"})
    later = pred[pred.year == 2025][["seg_id", "y"]].rename(columns={"y": "y_2025"})
    network = con.execute("SELECT seg_id, score AS hin, priority FROM segment_hin").df()
    table = table.merge(later, on="seg_id").merge(network, on="seg_id", how="left")
    table["hin"] = table.hin.fillna(-1.0)  # off-network streets rank last
    blocks = block_ids(table.mid_x, table.mid_y, BLOCK_FT)

    rows = []
    tiers = {"Whole network": ["Low", "Mid", "High"], "High and Mid tiers": ["Mid", "High"]}
    for tier, keep in tiers.items():
        on = table.priority.isin(keep).to_numpy()
        budget = table.miles[on].sum()
        for year in (2024, 2025):
            y = f"y_{year}"
            draws = bootstrap(table, y, on, blocks)
            hin_share = capture_share(table.hin, table.miles, table[y], budget_miles=budget)
            for j, m in enumerate(METHODS):
                share = capture_share(table[m], table.miles, table[y], budget_miles=budget)
                low, high = interval(draws[:, j])
                dlow, dhigh = interval(draws[:, j] - draws[:, 0])
                rows.append({"tier": tier, "miles": budget,
                             "share_of_miles": budget / table.miles.sum(), "crash_year": year,
                             "method": m, "captured": share, "ci_low": low, "ci_high": high,
                             "minus_hin": share - hin_share, "diff_low": dlow, "diff_high": dhigh})
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "hin_comparison.csv", index=False)
    published = con.execute("SELECT sum(ST_Length(geom)) / 5280 FROM hin2024").fetchone()[0]
    (RESULTS / "hin_setup.json").write_text(json.dumps({
        "published_miles": published, "matched_miles": float(table.miles[table.hin > 0].sum()),
        "rankings_frozen_at": f"{FROZEN}-01-01", "window_documented_by_sdot": "past five years",
        "exact_years_documented": False, "label": "descriptive"}, indent=2) + "\n")
    pd.set_option("display.width", 180, "display.max_columns", 20)
    print(windows.round(3).to_string(index=False))
    print(out.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
