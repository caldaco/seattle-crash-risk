-- Simplify in feet, then convert to longitude/latitude. This is the only step in EPSG:4326.
-- A 10 ft tolerance is invisible at street scale.
SELECT
    seg_id,
    description,
    road_class,
    speed_limit,
    ST_AsWKB(ST_Transform(ST_SimplifyPreserveTopology(geom, 10.0),
                          'EPSG:2926', 'EPSG:4326', always_xy := true)) AS wkb
FROM segments
WHERE in_scope
ORDER BY seg_id
