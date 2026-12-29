-- Raw parquet -> typed tables. Coordinates stay in EPSG:2926 (US survey feet).
-- Expects views raw_collisions, raw_streets and raw_hin2024.

CREATE OR REPLACE TABLE crashes_all AS
SELECT
    OBJECTID                                        AS crash_id,
    REPORTNO                                        AS report_no,
    STATUS                                          AS status,
    ADDRTYPE                                        AS addr_type,      -- B = block, I = intersection, A = alley
    INTKEY                                          AS int_key,
    SEGKEY                                          AS city_seg_key,   -- used only to check our own join
    INCDTTM                                         AS incident_text,
    CAST(make_timestamp(CAST(INCDATE AS BIGINT) * 1000) AS DATE) AS crash_date,
    CAST(make_timestamp(CAST(ADDDTTM AS BIGINT) * 1000) AS DATE) AS added_date,
    -- The INJURIES/SERIOUSINJURIES/FATALITIES counts are mostly blank before 2013 and patchy
    -- in 2017-18, so severity comes from the description field, which is filled in every year.
    COALESCE(MAXSEVERITYDESC IN
        ('Injury Collision', 'Serious Injury Collision', 'Fatal Collision'), FALSE) AS is_injury,
    COALESCE(MAXSEVERITYDESC IN
        ('Serious Injury Collision', 'Fatal Collision'), FALSE)                     AS is_severe,
    COALESCE(PEDCOUNT, 0) + COALESCE(PEDCYLCOUNT, 0) > 0                            AS is_ped_bike,
    -- Crash types SDOT leaves out of half of its High Injury Network score.
    COALESCE(ST_COLLISIONTYPE IN ('Parked Car', 'Rear Ended', 'Sideswipe'), FALSE)  AS is_minor_type,
    COALESCE(INJURIES, 0) + COALESCE(SERIOUSINJURIES, 0) + COALESCE(FATALITIES, 0)  AS injured_people,
    MAXSEVERITYDESC IS NULL                         AS severity_missing,
    ST_GeomFromWKB(wkb)                             AS geom
FROM raw_collisions;

-- Duplicates: same report number, or same clock time at the same point.
-- Date-only timestamps are not enough evidence, so those rows are kept.
CREATE OR REPLACE TABLE crashes AS
WITH ranked AS (
    SELECT *,
        row_number() OVER (
            PARTITION BY COALESCE(report_no, 'id-' || crash_id)
            ORDER BY status = 'Matched' DESC, crash_id) AS rn_report,
        row_number() OVER (
            PARTITION BY CASE WHEN contains(incident_text, ':') AND geom IS NOT NULL
                              THEN incident_text || '|' || ST_X(geom) || '|' || ST_Y(geom)
                              ELSE 'id-' || crash_id END
            ORDER BY is_injury DESC, status = 'Matched' DESC, crash_id) AS rn_place
    FROM crashes_all
    WHERE year(crash_date) >= getvariable('first_year')
)
SELECT * EXCLUDE (rn_report, rn_place) FROM ranked WHERE rn_report = 1 AND rn_place = 1;

CREATE OR REPLACE TABLE hin2024 AS
SELECT FID AS hin_id, NAME AS name, HINSCORE AS score, HIN_PRIO AS priority,
       ST_GeomFromWKB(wkb) AS geom
FROM raw_hin2024;
