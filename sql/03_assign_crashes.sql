-- Assign each crash to street segments. Weights for one crash always sum to 1.

-- 1. Mid-block crashes: nearest segment within snap_ft. The search covers every street,
--    including freeways, so a freeway crash is never pushed onto a nearby city street.
CREATE OR REPLACE TABLE midblock_match AS
SELECT crash_id, city_seg_key, seg_id, in_scope, dist_ft
FROM (
    SELECT c.crash_id, c.city_seg_key, s.seg_id, s.in_scope,
           ST_Distance(c.geom, s.geom) AS dist_ft,
           row_number() OVER (PARTITION BY c.crash_id
                              ORDER BY ST_Distance(c.geom, s.geom), s.seg_id) AS rn
    FROM crashes c
    JOIN segments s ON ST_DWithin(c.geom, s.geom, getvariable('snap_ft'))
    WHERE c.addr_type = 'B'
)
WHERE rn = 1;

-- 2. Intersection crashes: every leg that meets at the intersection the city recorded.
--    If that key is unknown, use segments whose end point is within snap_ft of the crash.
CREATE OR REPLACE TABLE intersection_match AS
WITH by_key AS (
    SELECT c.crash_id, n.seg_id, n.art_class, n.in_scope, 'key' AS method
    FROM crashes c JOIN segment_nodes n ON n.node_id = c.int_key
    WHERE c.addr_type = 'I'
),
by_distance AS (
    SELECT DISTINCT c.crash_id, n.seg_id, n.art_class, n.in_scope, 'distance' AS method
    FROM crashes c
    JOIN segment_nodes n ON ST_DWithin(c.geom, n.node_geom, getvariable('snap_ft'))
    WHERE c.addr_type = 'I' AND c.crash_id NOT IN (SELECT crash_id FROM by_key)
)
SELECT * FROM by_key UNION ALL SELECT * FROM by_distance;

-- 3. Split each intersection crash across its in-scope legs.
--    weight:          equal split (main analysis)
--    weight_arterial: split only among the highest-class legs (sensitivity check)
CREATE OR REPLACE TABLE assignments AS
WITH legs AS (
    SELECT *, CASE art_class WHEN 0 THEN 99 ELSE art_class END AS class_rank   -- 1 = principal
    FROM intersection_match WHERE in_scope
),
ranked AS (
    SELECT *, class_rank = min(class_rank) OVER (PARTITION BY crash_id) AS is_top FROM legs
)
SELECT crash_id, seg_id, 'intersection' AS place,
       1.0 / count(*) OVER (PARTITION BY crash_id) AS weight,
       CASE WHEN is_top THEN 1.0 / count(*) FILTER (is_top) OVER (PARTITION BY crash_id)
            ELSE 0.0 END AS weight_arterial
FROM ranked
UNION ALL
SELECT crash_id, seg_id, 'midblock', 1.0, 1.0 FROM midblock_match WHERE in_scope;

-- 4. Why any crash was left out.
CREATE OR REPLACE TABLE crash_status AS
SELECT c.crash_id, year(c.crash_date) AS crash_year, c.addr_type, c.is_injury,
    CASE WHEN c.crash_id IN (SELECT crash_id FROM assignments)        THEN 'assigned'
         WHEN c.crash_id IN (SELECT crash_id FROM midblock_match)
           OR c.crash_id IN (SELECT crash_id FROM intersection_match) THEN 'freeway, trail or other out-of-scope street'
         WHEN c.geom IS NULL                                          THEN 'no location recorded'
         ELSE 'no street within snap distance' END AS outcome
FROM crashes c;
