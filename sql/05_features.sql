-- One row per in-scope segment for a single target year.
-- Variables: target_year   the year being predicted
--            known_before  only reports filed before 1 January of this year are visible
--            history_years length of the look-back window
-- History uses crash_year < target_year AND known_year < target_year, so nothing from the
-- target year or later can enter. The target itself is limited by known_before.
-- Sums are rounded because DuckDB adds in parallel: without it, 1/3 + 1/4 can differ in the last
-- digit between runs and change how tied streets are ordered.
WITH history AS (
    SELECT seg_id,
        round(sum({injury}) FILTER (crash_year = getvariable('target_year') - 1), 9) AS injury_1y,
        round(sum({injury}), 9)        AS injury_5y,
        round(sum(ped_bike_injury), 9) AS ped_bike_5y,
        round(sum(all_crashes), 9)     AS all_crashes_5y
    FROM panel
    WHERE crash_year BETWEEN getvariable('target_year') - getvariable('history_years')
                         AND getvariable('target_year') - 1
      AND {known} < getvariable('target_year')
      AND {place_filter}
    GROUP BY seg_id
),
target AS (
    SELECT seg_id, round(sum({injury}), 9) AS y, round(sum(severe), 9) AS y_severe
    FROM panel
    WHERE crash_year = getvariable('target_year')
      AND {known} < getvariable('known_before')
      AND {place_filter}
    GROUP BY seg_id
),
around AS (
    SELECT n.seg_id,
           round(sum(COALESCE(h.injury_5y, 0)) / sum(s.miles), 9) AS neighbor_injury_5y_per_mile
    FROM neighbors n
    JOIN segments s ON s.seg_id = n.neighbor_id
    LEFT JOIN history h ON h.seg_id = n.neighbor_id
    GROUP BY n.seg_id
)
SELECT
    s.seg_id, getvariable('target_year') AS year, s.miles, s.mid_x, s.mid_y, s.road_class,
    CASE s.art_class WHEN 0 THEN 4 ELSE s.art_class END AS class_rank,  -- 1 principal ... 4 local
    s.speed_limit, s.surface_width_ft, s.slope_pct, s.one_way,
    COALESCE(h.injury_1y, 0)      AS injury_1y,
    COALESCE(h.injury_5y, 0)      AS injury_5y,
    COALESCE(h.ped_bike_5y, 0)    AS ped_bike_5y,
    COALESCE(h.all_crashes_5y, 0) AS all_crashes_5y,
    COALESCE(a.neighbor_injury_5y_per_mile, 0) AS neighbor_injury_5y_per_mile,
    COALESCE(t.y, 0)              AS y,
    COALESCE(t.y_severe, 0)       AS y_severe
FROM segments s
LEFT JOIN history h USING (seg_id)
LEFT JOIN target  t USING (seg_id)
LEFT JOIN around  a USING (seg_id)
WHERE s.in_scope
ORDER BY s.seg_id
