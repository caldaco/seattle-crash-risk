"""Stage 4: write the two small files the web map reads."""
import json

import duckdb
import numpy as np
import pandas as pd
import shapely

from src.config import DB, DOCS, PROCESSED, SQL
from src.metrics import capture_share

METHODS = {"gradient_boosting": "m", "five_year": "f", "last_year": "l"}
CLASS_CODE = {"Principal arterial": 1, "Minor arterial": 2, "Collector arterial": 3,
              "Local street": 4, "Other": 5}
SHARES = np.round(np.arange(0.5, 20.01, 0.5), 1)  # slider positions, percent of street-miles
MAX_MB = 25


def rank_position(score, miles):
    """Percent of street-miles ranked at or above each street (small = treat first)."""
    order = np.lexsort((np.arange(len(score)), -np.asarray(score)))
    position = np.empty(len(score))
    position[order] = 100 * np.cumsum(np.asarray(miles)[order]) / np.sum(miles)
    return position


def main():
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("LOAD spatial")
    geo = con.execute((SQL / "06_web_export.sql").read_text()).df()
    con.close()
    pred = pd.read_parquet(PROCESSED / "predictions.parquet")
    year = int(pred.year.max())
    pred = pred[pred.year == year].drop(columns=["road_class", "speed_limit"])
    hot = pd.read_parquet(PROCESSED / "hotspots.parquet")[["seg_id", "hot"]]
    df = geo.merge(pred, on="seg_id", validate="1:1").merge(hot, on="seg_id", validate="1:1")
    for method, key in METHODS.items():
        df[key] = rank_position(df[method], df.miles)

    features = []
    for r in df.itertuples():
        coords = np.round(shapely.get_coordinates(shapely.from_wkb(bytes(r.wkb))), 5).tolist()
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {
                "n": r.description, "c": CLASS_CODE[r.road_class],
                "s": None if pd.isna(r.speed_limit) else int(r.speed_limit),
                "ft": round(r.miles * 5280),
                "p": round(r.gradient_boosting * r.miles, 2),  # expected crashes on this street
                "h": round(r.injury_5y, 1), "y": round(r.y, 1), "g": int(r.hot),
                **{k: round(getattr(r, k), 2) for k in METHODS.values()},
            }})
    out = DOCS / "data"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "streets.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features},
                               separators=(",", ":")))
    summary = {
        "year": year, "miles": round(float(df.miles.sum()), 1),
        "injury_crashes": round(float(df.y.sum())), "shares": SHARES.tolist(),
        "captured": {key: [round(capture_share(df[m], df.miles, df.y, s / 100), 4) for s in SHARES]
                     for m, key in METHODS.items()},
    }
    (out / "summary.json").write_text(json.dumps(summary, separators=(",", ":")) + "\n")
    size = path.stat().st_size / 1e6
    if size > MAX_MB:
        raise RuntimeError(f"{path.name} is {size:.1f} MB; the limit is {MAX_MB} MB")
    print(f"wrote {len(features):,} streets, {size:.1f} MB")


if __name__ == "__main__":
    main()
