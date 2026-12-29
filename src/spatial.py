"""Stage 2: is crash risk clustered (Moran's I), and where are the hot spots (Gi*)?

Values are injury crashes per mile over the last five complete years. Very short segments
give wild rates, so rates are first shrunk toward the citywide mean (one prior for all
streets, so road class does not create clusters by itself).
"""
import json

import duckdb
import numpy as np
import pandas as pd
from esda import G_Local, Moran
from libpysal.weights import DistanceBand, W, fill_diagonal
from scipy.stats import false_discovery_control

from src.config import DB, LAST_YEAR, PROCESSED, RESULTS, SEED
from src.models import gamma_poisson_rate

YEARS = 5
BAND_FT = 1320.0  # a quarter mile: about a five-minute walk, three or four downtown blocks
ALPHA = 0.05
PERMUTATIONS = 999  # smallest p is 0.001, well below the FDR cutoff reported in the results


def load(con):
    return con.execute(f"""
        SELECT s.seg_id, s.miles, s.mid_x, s.mid_y, s.road_class,
               COALESCE(round(sum(p.injury), 9), 0) AS injury,
               COALESCE(round(sum(p.injury) FILTER (p.place = 'midblock'), 9), 0) AS injury_midblock
        FROM segments s
        LEFT JOIN panel p ON p.seg_id = s.seg_id
             AND p.crash_year BETWEEN {LAST_YEAR - YEARS + 1} AND {LAST_YEAR}
        WHERE s.in_scope GROUP BY ALL ORDER BY s.seg_id""").df()


def network_weights(con, ids):
    pairs = con.execute("SELECT seg_id, neighbor_id FROM neighbors ORDER BY 1, 2").df()
    near = {i: [] for i in ids}
    for seg, other in pairs.itertuples(index=False):
        near[seg].append(other)
    return W(near, id_order=list(ids), silence_warnings=True)


def moran(values, w):
    w.transform = "r"
    np.random.seed(SEED)
    m = Moran(values, w, permutations=999)
    return {"I": m.I, "expected_I": m.EI, "z_permutation": m.z_sim, "p_permutation": m.p_sim,
            "mean_neighbors": w.mean_neighbors, "segments_without_neighbors": len(w.islands)}


def main():
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("LOAD spatial")
    df = load(con)
    exposure = df.miles * YEARS
    rate = gamma_poisson_rate(df.injury, exposure)
    rate_mid = gamma_poisson_rate(df.injury_midblock, exposure)

    w_net = network_weights(con, df.seg_id)
    w_band = DistanceBand(df[["mid_x", "mid_y"]].to_numpy(), BAND_FT, binary=True,
                          silence_warnings=True)
    result = {
        "years": [LAST_YEAR - YEARS + 1, LAST_YEAR],
        "moran": {
            "network_all_crashes": moran(rate, w_net),
            # Splitting an intersection crash gives touching segments the same value, which
            # inflates Moran's I. Mid-block crashes are never split, so this is the fair check.
            "network_midblock_only": moran(rate_mid, w_net),
            "quarter_mile_midblock_only": moran(rate_mid, w_band),
        },
    }

    isolated = np.array([len(w_band.neighbors[i]) == 0 for i in w_band.id_order])
    # Gi* includes the segment itself, hence the filled diagonal.
    w_star = fill_diagonal(w_band, 1.0)
    w_star.transform = "b"
    g = G_Local(rate.to_numpy(), w_star, transform="B", star=True, permutations=PERMUTATIONS,
                seed=SEED, n_jobs=1)  # one worker is faster than several here
    # One-sided permutation p-value for "hot", then Benjamini-Hochberg across all segments.
    p_hot = np.where(g.Zs > 0, g.p_sim, 1 - g.p_sim)
    p_hot[isolated] = 1.0  # no neighbors to shuffle, so the test means nothing
    p_adj = false_discovery_control(np.clip(p_hot, 0, 1), method="bh")
    df["gi_z"], df["p_hot"], df["p_hot_fdr"] = g.Zs, p_hot, p_adj
    df["hot"] = p_adj < ALPHA
    df["rate_per_mile_year"] = rate
    df.to_parquet(PROCESSED / "hotspots.parquet", index=False)

    result["gi_star"] = {
        "band_ft": BAND_FT, "permutations": PERMUTATIONS, "fdr_alpha": ALPHA,
        "segments_tested": len(df), "isolated_segments_set_to_not_hot": int(isolated.sum()),
        "largest_p_called_hot": float(p_hot[p_adj < ALPHA].max()),
        "hot_without_correction": int((p_hot < ALPHA).sum()),
        "hot_after_fdr": int(df.hot.sum()),
        "hot_share_of_miles": float(df.miles[df.hot].sum() / df.miles.sum()),
        "hot_share_of_injury_crashes": float(df.injury[df.hot].sum() / df.injury.sum()),
        "median_neighbors_in_band": float(np.median(list(w_band.cardinalities.values()))),
    }
    names = con.execute("SELECT seg_id, street FROM segments").df()
    top = (df[df.hot].merge(names).groupby("street", as_index=False)
           .agg(hot_miles=("miles", "sum"), injury_crashes=("injury", "sum"))
           .sort_values("injury_crashes", ascending=False).head(15).round(2))
    top.to_csv(RESULTS / "hotspot_streets.csv", index=False)
    (RESULTS / "spatial_stats.json").write_text(json.dumps(result, indent=2, default=float) + "\n")
    print(json.dumps(result, indent=1, default=float))
    print(pd.read_csv(RESULTS / "hotspot_streets.csv").to_string(index=False))


if __name__ == "__main__":
    main()
