"""Write README.md from src/readme_template.md. Every number comes from a file in results/."""
import json

import pandas as pd

from src.config import MAIN_SHARE, RESULTS, ROOT, TEST_YEARS

LABELS = {"random": "Random streets", "last_year": "Last year's crash count per mile",
          "five_year": "Five-year crash count per mile", "empirical_bayes": "Empirical Bayes",
          "gradient_boosting": "Gradient boosting (Poisson)"}


def pct(x, digits=1):
    return f"{100 * x:.{digits}f}%"


def points(x):
    return f"{100 * x:.1f}"


def load(name):
    return json.loads((RESULTS / name).read_text())


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(["---"] + ["---:"] * (len(header) - 1)) + "|"]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])


def render():
    quality, setup, spatial = load("data_quality.json"), load("backtest_setup.json"), load("spatial_stats.json")
    manifest = load("data_manifest.json")
    summary = pd.read_csv(RESULTS / "backtest_summary.csv")
    diff = pd.read_csv(RESULTS / "backtest_differences.csv")
    by_year = pd.read_csv(RESULTS / "backtest_by_year.csv")
    sens = pd.read_csv(RESULTS / "sensitivity.csv").pivot(index="variant", columns="method", values="captured")
    hin = pd.read_csv(RESULTS / "hin_comparison.csv")
    windows = pd.read_csv(RESULTS / "hin_window_check.csv")
    yearly = pd.read_csv(RESULTS / "data_quality_by_year.csv").set_index("year")

    injury = summary[(summary.target == "injury") & (summary.block_miles == 1)]
    severe = summary[summary.target == "serious_or_fatal"].set_index("method")
    cell = injury.set_index(["method", "share_of_miles"])
    main = cell.xs(MAIN_SHARE, level="share_of_miles")
    d = diff[(diff.target == "injury") & (diff.block_miles == 1) & (diff.share_of_miles == MAIN_SHARE)]
    d = d.set_index(["method", "minus"])
    gap = lambda m, ref: (f"{points(d.difference[m, ref])} points "  # noqa: E731
                          f"(95% interval {points(d.ci_low[m, ref])} to {points(d.ci_high[m, ref])})")

    results = table(
        ["Method", "Top 1%", "**Top 5%**", "95% interval at 5%", "Top 10%", "Serious or fatal, top 5%"],
        [[LABELS[m], pct(cell.captured[m, 0.01]), f"**{pct(main.captured[m])}**",
          "exact" if m == "random" else f"{pct(main.ci_low[m])} to {pct(main.ci_high[m])}",
          pct(cell.captured[m, 0.10]), pct(severe.captured[m])] for m in LABELS])
    years = by_year[by_year.share_of_miles == MAIN_SHARE].pivot(index="year", columns="method", values="captured")
    year_table = table(["Test year", "Last year's count", "Five-year count", "Empirical Bayes", "Gradient boosting"],
                       [[str(y), *(pct(years.loc[y, m]) for m in list(LABELS)[1:])] for y in TEST_YEARS])
    sens_table = table(["Assumption", "Last year's count", "Five-year count", "Empirical Bayes", "Gradient boosting"],
                       [[v, *(pct(sens.loc[v, m]) for m in list(LABELS)[1:])]
                        for v in ["Main analysis", *[i for i in sens.index if i != "Main analysis"]]])
    whole = hin[(hin.tier == "Whole network") & (hin.crash_year == 2025)].set_index("method")
    hin_table = table(["Ranking", "2025 injury crashes captured", "Difference from the city network (95% interval)"], [
        [{"hin": "SDOT 2024 High Injury Network", **LABELS}[m], pct(whole.captured[m]),
         "" if m == "hin" else f"{100 * whole.minus_hin[m]:+.1f} points ({100 * whole.diff_low[m]:+.1f} to "
                               f"{100 * whole.diff_high[m]:+.1f})"]
        for m in ["hin", *list(LABELS)[1:]]])
    ablation = pd.read_csv(RESULTS / "ablation.csv").set_index(["method", "share_of_miles"]).captured
    outcomes = {o["outcome"]: o["crashes"] for o in quality["injury_outcomes"]}
    moran, gi = spatial["moran"], spatial["gi_star"]
    gbm_wins = int((years.gradient_boosting > years.five_year).sum())

    values = {
        "model": pct(main.captured.gradient_boosting), "last": pct(main.captured.last_year),
        "five": pct(main.captured.five_year),
        "gap_model_last": gap("gradient_boosting", "last_year"), "gap_five_last": gap("five_year", "last_year"),
        "gap_model_five": gap("gradient_boosting", "five_year"), "gap_eb_five": gap("empirical_bayes", "five_year"),
        "gbm_wins": gbm_wins, "n_years": len(TEST_YEARS), "first_test": TEST_YEARS[0], "last_test": TEST_YEARS[-1],
        "tested": f"{setup['injury_crashes_tested']:,.0f}", "treated_miles": f"{setup['miles_treated_at_main_share']:.0f}",
        "miles": f"{setup['miles']:,.0f}", "segments": f"{setup['segments']:,}", "draws": f"{setup['bootstrap_draws']:,}",
        "history_only": pct(ablation["gbm_without_road_attributes", MAIN_SHARE]),
        "eb_mid": pct(sens.empirical_bayes["Mid-block crashes only"]),
        "five_mid": pct(sens.five_year["Mid-block crashes only"]),
        "results_table": results, "year_table": year_table, "sensitivity_table": sens_table, "hin_table": hin_table,
        "hin_miles": f"{whole.miles.iloc[0]:.0f}", "hin_share": pct(whole.share_of_miles.iloc[0]),
        
        "rho_low": f"{windows.spearman_with_per_mile.min():.2f}", "rho_high": f"{windows.spearman_with_per_mile.max():.2f}",
        "crash_rows": f"{manifest['collisions']['downloaded_count']:,}",
        "download_date": manifest["collisions"]["downloaded_utc"][:10],
        "injury_total": f"{quality['injury_crashes']:,}", "match_rate": pct(quality["match_rate"]),
        "no_location": outcomes["no location recorded"],
        "out_of_scope": outcomes["freeway, trail or other out-of-scope street"],
        "duplicates": quality["duplicates_removed"], "agreement": pct(quality["midblock_agreement_with_city_key"], 0),
        "max_snap": "less than 0.001" if quality["midblock_distance_ft"]["max"] < 0.001
        else f"{quality['midblock_distance_ft']['max']:.3f}",
        "n2012": f"{yearly.injury_by_severity_field[2012]:,}", "n2013": f"{yearly.injury_by_severity_field[2013]:,}",
        "lag99": f"{yearly.p99_report_lag_days[2024]:.0f}", "late2025": pct(yearly.share_added_after_year_end[2025], 0),
        "moran_all": f"{moran['network_all_crashes']['I']:.2f}", "moran_mid": f"{moran['network_midblock_only']['I']:.2f}",
        "moran_p": moran["network_midblock_only"]["p_permutation"],
        "hot": f"{gi['hot_after_fdr']:,}", "hot_raw": f"{gi['hot_without_correction']:,}",
        "hot_miles": pct(gi["hot_share_of_miles"], 0), "hot_crashes": pct(gi["hot_share_of_injury_crashes"], 0),
    }
    text = (ROOT / "src" / "readme_template.md").read_text()
    for key, value in values.items():
        if "{{" + key + "}}" not in text:
            raise KeyError(f"unused value: {key}")
        text = text.replace("{{" + key + "}}", str(value))
    if "{{" in text:
        raise KeyError("template has a placeholder with no value")
    return text


if __name__ == "__main__":
    (ROOT / "README.md").write_text(render())
    print("wrote README.md")
