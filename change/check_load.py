"""Check random rows of the parquet files against Google's files and the country borders. Usage: check_load.py AREA [ZONE]"""
import glob
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
import rasterio
import shapely
from rasterio.warp import transform

import load

area, zone = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
files = sorted(glob.glob(f"{load.HERE}{area}/{zone}*.parquet"))
rng, step = np.random.default_rng(1), load.step_size()
polys, ids, names = load.countries()
index = pq.read_table(load.HERE + "aef_index.parquet", columns=["path", "year", "crs", "utm_west", "utm_south"])
rows, total, seen = [], 0, []
for f in files:
    t = pq.read_table(f)
    total += len(t)
    seen.append(t["id"].to_numpy())
    rows += t.take(rng.choice(len(t), min(len(t), max(3, 60 // len(files))), replace=False)).to_pylist()
seen = np.concatenate(seen)
assert len(np.unique(seen)) == len(seen), "a square is stored twice"


def place(i):
    z, r, c = i >> 40, i >> 20 & 0xFFFFF, i & 0xFFFFF
    return f"EPSG:{32600 + z}", c * 320 + 320, r * 320 + 160  # south zones are 327xx


def check(row):
    crs, x, y = place(row["id"])
    (lon,), (lat,) = transform(crs, "EPSG:4326", [x], [y])
    f = pc.field
    q = index.filter((f("crs") == crs) & (f("utm_west") <= x) & (f("utm_west") > x - 81920) & (f("utm_south") <= y) & (f("utm_south") > y - 81920)
                     & f("year").isin([2018, 2025])).to_pylist()
    v = {}
    for r in q:  # full-size file, read through GDAL's own coordinates rather than the loader's arithmetic
        with rasterio.open("/vsicurl/" + r["path"].replace("gs://", "https://storage.googleapis.com/"), overview_level=4) as ds:
            i, j = ds.index(x, y)
            a = ds.read(window=((i, i + 1), (j, j + 1)))[:, 0, 0].astype("f8")
        a = (a / 127.5) ** 2 * np.sign(a)
        v[r["year"]] = a / np.linalg.norm(a)
    got = np.array([row[f"c{k // 8}"] >> 8 * (k % 8) & 255 for k in range(64)]) - 128.0
    d = v[2025] - v[2018]
    inside = [int(n) for g, n in zip(polys, ids) if n == row["country"] and shapely.dwithin(g, shapely.Point(lon, lat), .006)]
    return np.abs(got * step - d).max() / step, bool(inside), abs(row["size"] / 1000 - np.linalg.norm(d))


with ThreadPoolExecutor(16) as ex:
    r = list(ex.map(check, rows))
off = np.array([x[0] for x in r])
print(f"{total:,} rows, all ids different. {len(r)} checked: largest error {off.max():.2f} steps, {(off > .51).sum()} over half a step (clipped), "
      f"{sum(x[1] for x in r)} in the right country, size error {max(x[2] for x in r):.4f}")
