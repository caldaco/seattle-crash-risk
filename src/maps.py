"""Static maps and the results chart. Reads files written by earlier steps, computes nothing new."""
import argparse
import json

import duckdb
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from src.config import CRS_FEET, DB, FEET_PER_MILE, FIGURES, MAIN_SHARE, PROCESSED, RESULTS

INK, MUTED, BASE = "#191919", "#5c5c5c", "#d9d9d6"
BLUES = ["#9dc8f7", "#519ced", "#2370cd", "#0e3d7e"]  # one hue, light to dark
ORANGE = "#d95a12"
SOURCE = ("Data: City of Seattle (SDOT) collisions and streets, downloaded {date}. "
          "Projection: EPSG:2926.\nShows where crashes concentrate, not risk per driver "
          "(no traffic volumes).")
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK, "savefig.dpi": 170})


def source_note():
    manifest = json.loads((RESULTS / "data_manifest.json").read_text())
    return SOURCE.format(date=manifest["collisions"]["downloaded_utc"][:10])


def streets():
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("LOAD spatial")
    df = con.execute("SELECT seg_id, miles, ST_AsWKB(geom) AS wkb FROM segments "
                     "WHERE in_scope").df()
    con.close()
    geometry = gpd.GeoSeries.from_wkb(df.wkb.map(bytes), crs=CRS_FEET)
    return gpd.GeoDataFrame(df.drop(columns="wkb"), geometry=geometry)


def draw(base, layers, title, subtitle, legend_title, path):
    """layers: list of (rows, color, line width, label), most important first."""
    fig, ax = plt.subplots(figsize=(7.6, 11.2))
    base.plot(ax=ax, color=BASE, linewidth=0.35)
    handles = []
    layers = layers[::-1]  # listed most important first; drawn last so they sit on top
    for rows, color, width, label in layers:
        rows.plot(ax=ax, color=color, linewidth=width, capstyle="round")
        handles.insert(0, Line2D([], [], color=color, lw=max(width, 2) + 0.8, label=label))
    handles.append(Line2D([], [], color=BASE, lw=2, label="Other city streets"))
    ax.set_axis_off()
    x0, y0, x1, y1 = base.total_bounds
    ax.set_xlim(x0 - 1500, x1 + 1500)
    ax.set_ylim(y0 - 5000, y1 + 1000)
    leg = ax.legend(handles=handles, title=legend_title, loc="upper left", frameon=False,  # over Elliott Bay
                    fontsize=8.5, title_fontsize=9, bbox_to_anchor=(-0.16, 0.585))
    leg._legend_box.align = "left"
    # Scale bar: two miles, drawn in map units (feet).
    sx, sy = x0, y0 - 2500
    ax.plot([sx, sx + 2 * FEET_PER_MILE], [sy, sy], color=INK, lw=2, solid_capstyle="butt")
    for k in range(3):
        ax.plot([sx + k * FEET_PER_MILE] * 2, [sy, sy + 700], color=INK, lw=1.2)
        ax.text(sx + k * FEET_PER_MILE, sy + 1000, f"{k}" + (" miles" if k == 2 else ""),
                ha="center", fontsize=8)
    ax.annotate("N", (0.96, 0.05), (0.96, 0.10), xycoords="axes fraction", ha="center",
                fontsize=10, arrowprops={"arrowstyle": "<-", "color": INK, "lw": 1.4})
    fig.text(0.06, 0.965, title, fontsize=14.5, weight="bold", va="top")
    fig.text(0.06, 0.94, subtitle, fontsize=9.5, color=MUTED, va="top", linespacing=1.35)
    fig.text(0.06, 0.018, source_note(), fontsize=7.5, color=MUTED, linespacing=1.4)
    fig.subplots_adjust(left=0.04, right=0.97, top=0.90, bottom=0.055)
    fig.savefig(path, facecolor="white")
    plt.close(fig)
    print("wrote", path.name)


def quantile_layers(gdf, column, cuts, labels):
    """Split by share of street-miles, so each color covers a stated amount of road."""
    ranked = gdf.sort_values(column, ascending=False)
    position = ranked.miles.cumsum() / ranked.miles.sum()
    edges = [0, *cuts]
    parts = [(ranked[(position > lo) & (position <= hi)], label)
             for lo, hi, label in zip(edges[:-1], edges[1:], labels, strict=True)]
    colors, widths = BLUES[::-1][:len(cuts)], np.linspace(2.4, 0.9, len(cuts))
    return [(rows, c, w, label) for (rows, label), c, w in zip(parts, colors, widths, strict=True)]


def spatial_maps(gdf):
    hot = pd.read_parquet(PROCESSED / "hotspots.parquet")
    stats = json.loads((RESULTS / "spatial_stats.json").read_text())
    years = "{}-{}".format(*stats["years"])
    g = gdf.merge(hot[["seg_id", "rate_per_mile_year", "hot"]], on="seg_id")
    cuts, labels = [0.01, 0.05, 0.10, 0.20], ["Top 1% of street-miles", "1-5%", "5-10%", "10-20%"]
    draw(g, quantile_layers(g, "rate_per_mile_year", cuts, labels),
         "Injury crashes cluster on a small set of arterials",
         f"Injury and fatal crashes per mile, {years}. Rates on short segments are\n"
         "smoothed toward the city average.",
         "Crash rate rank", FIGURES / "map_crash_rate.png")
    gi = stats["gi_star"]
    draw(g, [(g[g.hot], ORANGE, 1.3, "Hot spot (5% false discovery rate)")],
         f"Hot spots cover {gi['hot_share_of_miles']:.0%} of street-miles and "
         f"{gi['hot_share_of_injury_crashes']:.0%} of injury crashes",
         f"Getis-Ord Gi* on {years} injury crash rates, quarter-mile neighborhoods,\n"
         "corrected for testing every street at once.",
         "Gi* result", FIGURES / "map_hot_spots.png")


def top_miles(g, column, share):
    ranked = g.sort_values(column, ascending=False)
    return set(ranked.seg_id[ranked.miles.cumsum() <= share * ranked.miles.sum()])


def model_maps(gdf):
    pred = pd.read_parquet(PROCESSED / "predictions.parquet")
    year = int(pred.year.max())
    g = gdf.merge(pred[pred.year == year].drop(columns="miles"), on="seg_id")
    cuts, labels = [0.01, 0.05, 0.10, 0.20], ["Top 1% of street-miles", "1-5%", "5-10%", "10-20%"]
    draw(g, quantile_layers(g, "gradient_boosting", cuts, labels),
         f"Predicted injury crash risk for {year}",
         f"Gradient boosting model, using only reports filed before 1 January {year}.",
         "Predicted crashes per mile", FIGURES / "map_predicted_risk.png")
    model, last = top_miles(g, "gradient_boosting", MAIN_SHARE), top_miles(g, "last_year", MAIN_SHARE)
    pick = lambda ids: g[g.seg_id.isin(ids)]  # noqa: E731
    draw(g, [(pick(model & last), "#0e3d7e", 2.0, "Both"),
             (pick(model - last), "#519ced", 1.6, "Only the model"),
             (pick(last - model), ORANGE, 1.6, f"Only the {year - 1} count")],
         f"Which streets make the top {MAIN_SHARE:.0%}?",
         f"Model picks for {year} against the streets with the most injury crashes per mile\n"
         f"in {year - 1}. Same street mileage for each.",
         "Picked by", FIGURES / "map_model_vs_last_year.png")


NAMES = {"random": "Random streets", "last_year": "Last year's crash count",
         "five_year": "Five-year crash count", "empirical_bayes": "Empirical Bayes",
         "gradient_boosting": "Gradient boosting"}


def results_chart():
    s = pd.read_csv(RESULTS / "backtest_summary.csv")
    s = s[(s.target == "injury") & (s.share_of_miles == MAIN_SHARE) & (s.block_miles == 1)]
    setup = json.loads((RESULTS / "backtest_setup.json").read_text())
    s = s.set_index("method").loc[list(NAMES)[::-1]]
    fig, ax = plt.subplots(figsize=(8.2, 3.7))
    y = np.arange(len(s))
    ax.barh(y, s.captured * 100, height=0.55, color="#257de0")
    ax.hlines(y, s.ci_low * 100, s.ci_high * 100, color=INK, lw=1.4)
    for i, (value, high) in enumerate(zip(s.captured, s.ci_high, strict=True)):
        ax.text(high * 100 + 0.8, i, f"{value:.1%}", va="center", fontsize=9.5)
    ax.set_yticks(y, [NAMES[m] for m in s.index], fontsize=9.5)
    ax.set_xlim(0, 50)
    ax.set_xlabel("Share of next year's injury crashes captured (%)", fontsize=9, color=MUTED)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#bbbbbb")
    ax.tick_params(length=0)
    ax.xaxis.grid(True, color="#ececec", lw=0.8)
    ax.set_axisbelow(True)
    years = setup["test_years"]
    fig.text(0.015, 0.95, f"Treating {MAIN_SHARE:.0%} of street-miles: more history helps most, "
             "the model adds a little", fontsize=11.5, weight="bold", va="top")
    fig.text(0.015, 0.875, f"Test years {years[0]}-{years[-1]} pooled. Lines are 95% intervals from a "
             "one-mile spatial block bootstrap.", fontsize=8.5, color=MUTED, va="top")
    fig.subplots_adjust(left=0.215, right=0.97, top=0.80, bottom=0.14)
    fig.savefig(FIGURES / "capture_at_5_percent.png", facecolor="white")
    plt.close(fig)
    print("wrote capture_at_5_percent.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("part", choices=["spatial", "model"])
    part = ap.parse_args().part
    FIGURES.mkdir(exist_ok=True)
    gdf = streets()
    if part == "spatial":
        spatial_maps(gdf)
    else:
        model_maps(gdf)
        results_chart()


if __name__ == "__main__":
    main()
