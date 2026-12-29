"""Distances must be in feet, and web coordinates must land in Seattle as lon, lat."""
import pytest

from src.config import CRS_FEET, CRS_WEB


def test_segment_lengths_are_feet(con):
    lengths = dict(con.execute("SELECT seg_id, length_ft FROM segments").fetchall())
    miles = dict(con.execute("SELECT seg_id, miles FROM segments").fetchall())
    assert lengths[1] == pytest.approx(1000)
    assert miles[1] == pytest.approx(1000 / 5280)


def test_web_coordinates_are_lon_lat_in_seattle(con):
    q = f"""SELECT ST_X(p), ST_Y(p) FROM (SELECT ST_Transform(ST_StartPoint(geom),
            '{CRS_FEET}', '{CRS_WEB}', always_xy := true) AS p FROM segments WHERE seg_id = 1)"""
    lon, lat = con.execute(q).fetchone()
    assert -122.45 < lon < -122.22
    assert 47.48 < lat < 47.74


def test_projection_agrees_with_ground_distance(con):
    """1,000 ft measured on the ellipsoid should match the projected length to within 0.1%."""
    from pyproj import Geod, Transformer
    t = Transformer.from_crs(CRS_FEET, CRS_WEB, always_xy=True)
    (x1, y1), (x2, y2) = con.execute(
        "SELECT [ST_X(ST_StartPoint(geom)), ST_Y(ST_StartPoint(geom))],"
        "[ST_X(ST_EndPoint(geom)), ST_Y(ST_EndPoint(geom))] FROM segments WHERE seg_id = 1").fetchone()
    lon, lat = t.transform([x1, x2], [y1, y2])
    metres = Geod(ellps="GRS80").inv(lon[0], lat[0], lon[1], lat[1])[2]
    assert metres / 0.3048006096 == pytest.approx(1000, rel=1e-3)
