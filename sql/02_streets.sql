-- One row per street segment, with a flag for streets the city could plausibly treat.

CREATE OR REPLACE TABLE segments AS
SELECT
    COMPKEY                                     AS seg_id,
    ONSTREET                                    AS street,
    UNITDESC                                    AS description,
    ARTCLASS                                    AS art_class,
    CASE ARTCLASS WHEN 1 THEN 'Principal arterial'
                  WHEN 2 THEN 'Minor arterial'
                  WHEN 3 THEN 'Collector arterial'
                  WHEN 0 THEN 'Local street'
                  ELSE 'Other' END              AS road_class,
    NULLIF(SPEEDLIMIT, 0)                       AS speed_limit,
    NULLIF(SURFACEWIDTH, 0)                     AS surface_width_ft,   -- 0 means "not recorded"
    SLOPE_PCT                                   AS slope_pct,
    CASE ONEWAY WHEN 'Y' THEN 1 ELSE 0 END      AS one_way,
    NULLIF(INTKEYLO, 0)                         AS node_lo,
    NULLIF(INTKEYHI, 0)                         AS node_hi,
    ST_Length(g)                                AS length_ft,
    ST_Length(g) / 5280.0                       AS miles,
    ST_X(ST_LineInterpolatePoint(g, 0.5))       AS mid_x,
    ST_Y(ST_LineInterpolatePoint(g, 0.5))       AS mid_y,
    -- Out of scope: freeways and ramps (run by the state), trails, paths, alleys, private
    -- roads, and anything not in service.
    COALESCE(ARTCLASS IN (0, 1, 2, 3, 9), FALSE)
        AND COALESCE(STATUS, '') IN ('INSVC', 'TEMPOUTSVC')
        AND COALESCE(PVMTCATEGORY, '') NOT IN ('MLTUSETRL', 'PATHWAY', 'ALLEY', 'PVMTTOPARK')
        AND COALESCE(STREETTYPE, '') <> 'Alley'
        AND COALESCE(OWNER, '') <> 'PRIV'
        AND NOT regexp_matches(COALESCE(ONSTREET, ''), '\b(TRL|TRAIL)\b')       AS in_scope,
    g                                           AS geom
FROM (SELECT *, ST_GeomFromWKB(wkb) AS g FROM raw_streets);

-- Every segment touches up to two intersections (nodes).
CREATE OR REPLACE TABLE segment_nodes AS
SELECT DISTINCT seg_id, node_id, art_class, in_scope, node_geom
FROM (
    SELECT seg_id, node_lo AS node_id, art_class, in_scope, ST_StartPoint(geom) AS node_geom FROM segments
    UNION ALL
    SELECT seg_id, node_hi, art_class, in_scope, ST_EndPoint(geom) FROM segments WHERE node_hi IS DISTINCT FROM node_lo
)
WHERE node_id IS NOT NULL;

-- In-scope segments are neighbors when they share an intersection.
CREATE OR REPLACE TABLE neighbors AS
SELECT DISTINCT a.seg_id, b.seg_id AS neighbor_id
FROM segment_nodes a
JOIN segment_nodes b ON a.node_id = b.node_id AND a.seg_id <> b.seg_id
WHERE a.in_scope AND b.in_scope;
