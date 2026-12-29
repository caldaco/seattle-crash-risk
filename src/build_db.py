"""Load raw data into DuckDB, run the SQL files in order, and write data-quality reports."""
import json

import duckdb

from src.config import DB, FIRST_YEAR, LAST_YEAR, LAYERS, PROCESSED, RAW, RESULTS, SNAP_FT, SQL

STEPS = ["01_staging.sql", "02_streets.sql", "03_assign_crashes.sql", "04_panel.sql"]


def build(con, raw_dir, snap_ft=SNAP_FT, first_year=FIRST_YEAR):
    con.execute("INSTALL spatial; LOAD spatial")
    con.execute(f"SET VARIABLE snap_ft = {float(snap_ft)}")
    con.execute(f"SET VARIABLE first_year = {int(first_year)}")
    for name in LAYERS:
        con.execute(f"CREATE OR REPLACE TEMP VIEW raw_{name} AS "
                    f"SELECT * FROM read_parquet('{raw_dir}/{name}.parquet')")
    for step in STEPS:
        con.execute((SQL / step).read_text())
    return con


def quality_report(con):
    rows = lambda q: con.execute(q).df().to_dict("records")  # noqa: E731
    one = lambda q: con.execute(q).fetchone()  # noqa: E731
    span = f"BETWEEN {FIRST_YEAR} AND {LAST_YEAR}"
    assigned, total = one(f"SELECT count(*) FILTER (outcome = 'assigned'), count(*) "
                          f"FROM crash_status WHERE is_injury AND crash_year {span}")
    weight = one("SELECT round(sum(weight), 6), round(sum(weight_arterial), 6), "
                 "count(DISTINCT crash_id) FROM assignments")
    agree, n_mid = one("SELECT count(*) FILTER (seg_id = city_seg_key), count(*) FROM midblock_match")
    removed = one(f"SELECT (SELECT count(*) FROM crashes_all WHERE year(crash_date) >= {FIRST_YEAR})"
                  " - (SELECT count(*) FROM crashes)")[0]
    miles, n_seg = one("SELECT round(sum(miles), 6), count(*) FROM segments WHERE in_scope")
    return {
        "study_years": [FIRST_YEAR, LAST_YEAR],
        "injury_crashes": total,
        "injury_crashes_assigned": assigned,
        "match_rate": assigned / total,
        "injury_outcomes": rows(f"SELECT outcome, count(*) AS crashes FROM crash_status "
                                f"WHERE is_injury AND crash_year {span} GROUP BY 1 ORDER BY 2 DESC"),
        "injury_by_place": rows(f"SELECT place, round(sum(a.weight), 6) AS crashes FROM assignments a "
                                f"JOIN crashes c USING (crash_id) WHERE is_injury AND "
                                f"year(crash_date) {span} GROUP BY 1 ORDER BY 1"),
        "duplicates_removed": removed,
        "assigned_crashes_all_severities": weight[2],
        "sum_of_weights": weight[0],
        "sum_of_weights_arterial_rule": weight[1],
        "midblock_agreement_with_city_key": agree / n_mid,
        "midblock_distance_ft": rows(
            "SELECT round(quantile_cont(dist_ft, 0.5), 3) AS p50, round(quantile_cont(dist_ft, 0.99), 3) "
            "AS p99, round(max(dist_ft), 3) AS max FROM midblock_match")[0],
        "midblock_matched_by_cutoff_ft": {
            str(ft): one(f"SELECT count(*) FROM midblock_match WHERE dist_ft <= {ft}")[0]
            for ft in (1, 5, 10, 25, 50)},
        "intersection_match_method": rows("SELECT method, count(DISTINCT crash_id) AS crashes "
                                          "FROM intersection_match GROUP BY 1 ORDER BY 2 DESC"),
        "legs_per_intersection_crash": rows(
            "SELECT legs, count(*) AS crashes FROM (SELECT count(*) AS legs FROM assignments "
            "WHERE place = 'intersection' GROUP BY crash_id) GROUP BY 1 ORDER BY 1"),
        "segments_in_scope": n_seg, "miles_in_scope": miles,
        "segments_total": one("SELECT count(*) FROM segments")[0],
        "miles_total": one("SELECT round(sum(miles), 6) FROM segments")[0],
        "miles_by_class": rows("SELECT road_class, count(*) AS segments, round(sum(miles), 6) AS miles "
                               "FROM segments WHERE in_scope GROUP BY 1 ORDER BY 3 DESC"),
    }


YEARLY = """
SELECT year(crash_date) AS year, count(*) AS all_crashes,
    count(*) FILTER (is_injury)                          AS injury_by_severity_field,
    count(*) FILTER (injured_people > 0)                 AS injury_by_count_fields,
    count(*) FILTER (is_severe)                          AS serious_or_fatal,
    count(*) FILTER (is_injury AND geom IS NULL)         AS injury_without_location,
    count(*) FILTER (severity_missing)                   AS severity_missing,
    round(median(added_date - crash_date) FILTER (is_injury), 0)                AS median_report_lag_days,
    round(quantile_cont(added_date - crash_date, 0.99) FILTER (is_injury), 0)   AS p99_report_lag_days,
    round(avg((year(added_date) > year(crash_date))::INT) FILTER (is_injury), 4) AS share_added_after_year_end
FROM crashes_all WHERE year(crash_date) >= 2004 GROUP BY 1 ORDER BY 1
"""
MONTHLY = """
SELECT strftime(crash_date, '%Y-%m') AS month, count(*) AS all_crashes,
    count(*) FILTER (is_injury) AS injury_crashes
FROM crashes_all WHERE year(crash_date) >= 2013 GROUP BY 1 ORDER BY 1
"""


def main():
    PROCESSED.mkdir(parents=True, exist_ok=True)
    DB.unlink(missing_ok=True)
    con = build(duckdb.connect(str(DB)), RAW)
    con.execute(YEARLY).df().to_csv(RESULTS / "data_quality_by_year.csv", index=False)
    con.execute(MONTHLY).df().to_csv(RESULTS / "data_quality_by_month.csv", index=False)
    report = quality_report(con)
    (RESULTS / "data_quality.json").write_text(json.dumps(report, indent=2, default=float) + "\n")
    print(json.dumps(report, indent=1, default=float))
    con.close()


if __name__ == "__main__":
    main()
