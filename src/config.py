"""Settings used across the pipeline. Every analysis choice that matters lives here."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
SQL = ROOT / "sql"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"
DOCS = ROOT / "docs"
DB = PROCESSED / "seattle.duckdb"

CRS_FEET = "EPSG:2926"  # NAD83(HARN) / Washington North, US survey feet: all distances
CRS_WEB = "EPSG:4326"  # longitude/latitude: web map only
FEET_PER_MILE = 5280.0

_ARCGIS = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services"
LAYERS = {
    # SDOT_Collisions_All_Years_1 now requires a token. This is the city's current public
    # layer, found through the open data portal (item 0d31724b2d254be4905d30f0c440336e).
    "collisions": {
        "url": f"{_ARCGIS}/Collisions_All_Years_(ACTIVE)/FeatureServer/0",
        "fields": [
            "OBJECTID", "INCKEY", "COLDETKEY", "REPORTNO", "STATUS", "ADDRTYPE", "INTKEY",
            "SEGKEY", "LOCATION", "INCDATE", "INCDTTM", "ADDDTTM", "INJURIES",
            "SERIOUSINJURIES", "FATALITIES", "PEDCOUNT", "PEDCYLCOUNT", "JUNCTIONTYPE",
            "ST_COLLISIONTYPE", "MAXSEVERITYDESC", "SOURCE",
        ],
    },
    "streets": {
        "url": f"{_ARCGIS}/Seattle_Streets_1/FeatureServer/0",
        "fields": [
            "OBJECTID", "COMPKEY", "UNITDESC", "ONSTREET", "XSTRLO", "XSTRHI", "STATUS",
            "ARTCLASS", "ARTDESCRIPT", "SPEEDLIMIT", "ONEWAY", "SURFACEWIDTH", "SLOPE_PCT",
            "INTKEYLO", "INTKEYHI", "STREETTYPE", "PVMTCATEGORY", "OWNER",
        ],
    },
    "hin2024": {
        "url": f"{_ARCGIS}/Vision_Zero_High_Injury_Network_Score/FeatureServer/1",
        "fields": ["FID", "NAME", "HINSCORE", "HIN_PRIO"],
    },
}

# Severity recording changes sharply between 2012 and 2013, so earlier years are not comparable.
FIRST_YEAR = 2013
# 2026 is excluded: recent reports are still arriving (see results/data_quality.json).
LAST_YEAR = 2025
HISTORY_YEARS = 5  # same length as the window SDOT describes for its High Injury Network
FIRST_TARGET_YEAR = FIRST_YEAR + HISTORY_YEARS  # 2018: first year with a full history
TEST_YEARS = list(range(FIRST_TARGET_YEAR + 2, LAST_YEAR + 1))  # 2020-2025

# Half of a wide (100 ft) right-of-way. Beyond that a point is no longer on that street.
SNAP_FT = 50.0
SHARES = (0.01, 0.05, 0.10)
MAIN_SHARE = 0.05
BLOCK_FT = 5280.0  # one-mile bootstrap blocks
N_BOOT = 2000
SEED = 2026
