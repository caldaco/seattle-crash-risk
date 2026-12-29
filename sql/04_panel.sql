-- Crash totals by segment, crash year, and the year the report entered the city's database.
-- Keeping known_year lets the backtest see only reports that existed at the time.
CREATE OR REPLACE TABLE panel AS
SELECT
    a.seg_id,
    year(c.crash_date)                                      AS crash_year,
    greatest(year(c.added_date), year(c.crash_date))        AS known_year,
    a.place,
    sum(a.weight)          FILTER (c.is_injury)                  AS injury,
    sum(a.weight_arterial) FILTER (c.is_injury)                  AS injury_arterial,
    sum(a.weight)          FILTER (c.is_severe)                  AS severe,
    sum(a.weight)          FILTER (c.is_injury AND c.is_ped_bike) AS ped_bike_injury,
    sum(a.weight)                                                AS all_crashes,
    sum(a.weight)          FILTER (NOT c.is_minor_type)          AS non_minor_crashes
FROM assignments a
JOIN crashes c USING (crash_id)
GROUP BY ALL;

-- Which segments lie on SDOT's 2024 High Injury Network. A cross street touches the network
-- only at its end, so testing the segment midpoint keeps cross streets out.
CREATE OR REPLACE TABLE segment_hin AS
SELECT seg_id, hin_id, score, priority
FROM (
    SELECT s.seg_id, h.hin_id, h.score, h.priority,
           row_number() OVER (PARTITION BY s.seg_id ORDER BY h.score DESC, h.hin_id) AS rn
    FROM segments s
    JOIN hin2024 h ON ST_DWithin(ST_Point(s.mid_x, s.mid_y), h.geom, 15.0)
    WHERE s.in_scope
)
WHERE rn = 1;
