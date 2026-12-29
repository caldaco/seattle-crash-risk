"""Download the three city layers, check the row counts, and cache them as parquet."""
import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import quote

import pandas as pd
import requests
import shapely

from src.config import LAYERS, RAW, RESULTS

PAGE = 2000
WORKERS = 6  # enough to be quick without hammering a public server
NATIVE_WKID = 2926


def get_json(url, params, tries=6):
    """GET with exponential backoff. ArcGIS reports errors inside HTTP 200 responses."""
    for attempt in range(tries):
        try:
            r = requests.get(quote(url, safe=":/()"), params={**params, "f": "json"}, timeout=120)
            r.raise_for_status()
            body = r.json()
            if "error" in body:
                raise RuntimeError(body["error"])
            return body
        except (requests.RequestException, RuntimeError, ValueError):
            if attempt == tries - 1:
                raise
            time.sleep(2**attempt)


def to_wkb(geom):
    if not geom:
        return None
    if "paths" in geom:
        paths = [p for p in geom["paths"] if len(p) > 1]
        if not paths:
            return None
        lines = [shapely.LineString(p) for p in paths]
        return shapely.to_wkb(lines[0] if len(lines) == 1 else shapely.MultiLineString(lines))
    if geom.get("x") in (None, "NaN"):
        return None
    return shapely.to_wkb(shapely.Point(geom["x"], geom["y"]))


def download(name, layer):
    url, query = layer["url"], layer["url"] + "/query"
    meta = get_json(url, {})
    wkid = meta["extent"]["spatialReference"]["latestWkid"]
    if wkid != NATIVE_WKID:
        raise RuntimeError(f"{name}: expected EPSG:{NATIVE_WKID}, server returned {wkid}")
    missing = set(layer["fields"]) - {f["name"] for f in meta["fields"]}
    if missing:
        raise RuntimeError(f"{name}: fields missing from server: {sorted(missing)}")

    def count():
        return get_json(query, {"where": "1=1", "returnCountOnly": "true"})["count"]

    def page(offset):
        return get_json(query, {
            "where": "1=1", "outFields": ",".join(layer["fields"]),
            "orderByFields": meta["objectIdField"],
            "resultOffset": offset, "resultRecordCount": PAGE, "outSR": NATIVE_WKID,
        })["features"]

    expected = count()
    with ThreadPoolExecutor(WORKERS) as pool:
        pages = list(pool.map(page, range(0, expected, PAGE)))
    rows = [{**f["attributes"], "wkb": to_wkb(f.get("geometry"))} for p in pages for f in p]
    df = pd.DataFrame(rows)
    ids = df[meta["objectIdField"]]
    if len(df) != expected or ids.duplicated().any() or count() != expected:
        raise RuntimeError(f"{name}: got {len(df)} rows ({ids.nunique()} unique), "
                           f"server says {expected}. Re-run the download.")
    path = RAW / f"{name}.parquet"
    df.to_parquet(path, index=False)
    print(f"{name}: {len(df):,} rows match the server count")
    return {
        "source_url": url, "layer_name": meta["name"],
        "downloaded_utc": datetime.now(UTC).strftime("%Y-%m-%d %H:%M"),
        "server_count": expected, "downloaded_count": len(df),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--force", action="store_true", help="download again even if cached")
    force = ap.parse_args().force
    RAW.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(exist_ok=True)
    manifest_path = RESULTS / "data_manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for name, layer in LAYERS.items():
        if (RAW / f"{name}.parquet").exists() and name in manifest and not force:
            print(f"{name}: using cached copy from {manifest[name]['downloaded_utc']} UTC")
            continue
        manifest[name] = download(name, layer)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
