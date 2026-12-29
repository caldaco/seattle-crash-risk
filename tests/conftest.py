"""A tiny hand-made street grid with known answers. Used only for tests, never for results.

        n1 ---- seg 1 ---- n2 ---- seg 2 ---- n3
                            |
                          seg 3
                            |
                           n4          seg 9 is a freeway 30 ft north of seg 1
"""
import duckdb
import pandas as pd
import pytest
import shapely

from src.build_db import build

X0, Y0 = 1_270_000.0, 225_000.0  # downtown Seattle in EPSG:2926


def day(text):
    return int(pd.Timestamp(text).timestamp() * 1000)


def street(seg_id, coords, lo, hi, art_class=1, **extra):
    row = {
        "OBJECTID": seg_id, "COMPKEY": seg_id, "UNITDESC": f"SEGMENT {seg_id}",
        "ONSTREET": f"STREET {seg_id}", "XSTRLO": "", "XSTRHI": "", "STATUS": "INSVC",
        "ARTCLASS": art_class, "ARTDESCRIPT": "", "SPEEDLIMIT": 25, "ONEWAY": "N",
        "SURFACEWIDTH": 40.0, "SLOPE_PCT": 1, "INTKEYLO": lo, "INTKEYHI": hi,
        "STREETTYPE": "", "PVMTCATEGORY": "ART", "OWNER": " ",
        "wkb": shapely.to_wkb(shapely.LineString([(X0 + x, Y0 + y) for x, y in coords])),
    }
    return {**row, **extra}


def crash(crash_id, xy, addr_type="B", int_key=None, date="2018-06-01 12:00", added=None,
          severity="Injury Collision", **extra):
    row = {
        "OBJECTID": crash_id, "INCKEY": crash_id, "COLDETKEY": crash_id,
        "REPORTNO": f"R{crash_id}", "STATUS": "Matched", "ADDRTYPE": addr_type,
        "INTKEY": int_key, "SEGKEY": None, "LOCATION": "", "INCDATE": day(date[:10]),
        "INCDTTM": f"{date} #{crash_id}", "ADDDTTM": day(added or date[:10]),
        "INJURIES": 0, "SERIOUSINJURIES": 0, "FATALITIES": 0, "PEDCOUNT": 0, "PEDCYLCOUNT": 0,
        "JUNCTIONTYPE": "", "ST_COLLISIONTYPE": "Angles", "MAXSEVERITYDESC": severity,
        "SOURCE": "PTCR",
        "wkb": None if xy is None else shapely.to_wkb(shapely.Point(X0 + xy[0], Y0 + xy[1])),
    }
    return {**row, **extra}


STREETS = [
    street(1, [(0, 0), (1000, 0)], 101, 102, art_class=1),
    street(2, [(1000, 0), (2000, 0)], 102, 103, art_class=1),
    street(3, [(1000, 0), (1000, -500)], 102, 104, art_class=0, SURFACEWIDTH=0.0),
    street(9, [(0, 30), (1000, 30)], 901, 902, art_class=5),
]
CRASHES = [
    crash(1, (500, 2)),                                     # mid-block on seg 1
    crash(2, (500, 29)),                                    # on the freeway: must not move to seg 1
    crash(3, (1000, 0), "I", 102),                          # three legs
    crash(4, (1005, 3), "I", 999999),                       # unknown key: fall back to distance
    crash(5, (1500, 400)),                                  # nothing within 50 ft
    crash(6, None),                                         # no location
    crash(7, (500, 2), severity="Property Damage Only Collision"),
    crash(8, (1500, 0), date="2019-03-01 12:00"),
    crash(9, (1500, 0), date="2019-12-20 12:00", added="2020-02-10"),  # filed late
    crash(10, (1500, 0), REPORTNO="R8", date="2019-03-01 12:00"),      # duplicate of crash 8
    crash(11, (500, 0), date="2020-05-01 12:00", severity="Fatal Collision"),
]


def make_db(directory, crashes=CRASHES, streets=STREETS):
    pd.DataFrame(crashes).to_parquet(directory / "collisions.parquet")
    pd.DataFrame(streets).to_parquet(directory / "streets.parquet")
    hin = [{"FID": 1, "NAME": "STREET 1", "HINSCORE": 50.0, "HIN_PRIO": "High",
            "wkb": shapely.to_wkb(shapely.LineString([(X0, Y0), (X0 + 2000, Y0)]))}]
    pd.DataFrame(hin).to_parquet(directory / "hin2024.parquet")
    return build(duckdb.connect(), directory)


@pytest.fixture
def con(tmp_path):
    return make_db(tmp_path)
