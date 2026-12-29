"""Does the mining recipe carry over to new solar farms in Spain? Usage: second_case.py prep | test spain|peru
Fixed before the first score was seen:
- Same split, merging, 320 m cells, 20 draws, "direction and size" score, and look-alike filter as mine_vs_farm.py.
- New = built 2019 to 2023 on the Global Renewables Watch map (MIT). Built in 2018 or 2024 = ignored.
- Look-alikes = the 10% of cells that changed most and hold none of the target. No other map is needed.
- Pass: median of 35 or more of 50 with the filter, and at least 80% of targets and 80% of look-alikes named correctly."""
import json
import os
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import prep

ROOT = os.path.dirname(os.path.abspath(__file__))
AREA = sys.argv[2] if len(sys.argv) > 2 else "spain"
if AREA == "spain":
    os.chdir(ROOT + "/data/spain")
    prep.REGION, prep.CRS = (-6.0, 37.0, -1.0, 40.5), "EPSG:32630"
    prep.X0, prep.Y0, prep.NT = 172320, 4014080, 7
else:
    os.chdir(ROOT)


def polygons():
    import shapely
    from rasterio.warp import transform_bounds, transform
    c = sqlite3.connect("file:data/solar.gpkg?mode=ro", uri=True)
    rows = c.execute("select geom, construction_year from solar_all_2024q2 where COUNTRY = 'Spain'").fetchall()
    skip = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}  # GeoPackage header: envelope size by code
    geo = shapely.from_wkb([g[8 + skip[g[3] >> 1 & 7]:] for g, _ in rows])
    geo = shapely.transform(geo, lambda p: np.column_stack(transform("EPSG:3857", prep.CRS, p[:, 0], p[:, 1])))
    return geo, np.array([y for _, y in rows])


def prepare():
    import pyarrow.compute as pc
    import pyarrow.parquet as pq
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    from rasterio.warp import transform
    t = pq.read_table(ROOT + "/data/aef_index.parquet")
    t = t.filter(pc.equal(t["utm_zone"], "30N"))
    w, s, e, n = prep.REGION
    jobs = [(r, c) for r in t.select(["path", "year", "utm_west", "utm_south", "wgs84_west", "wgs84_south",
                                      "wgs84_east", "wgs84_north"]).to_pylist() for c in (640, 320)
            if r["year"] in (2018, 2024) and r["wgs84_west"] < e and r["wgs84_east"] > w
            and r["wgs84_south"] < n and r["wgs84_north"] > s]
    jobs.sort(key=lambda j: -j[1])
    with ThreadPoolExecutor(16) as ex:
        list(ex.map(prep.fetch_tile, jobs))
    geo, year = polygons()
    side = prep.NT * prep.TILE
    kinds = {"new": (year >= 2019) & (year <= 2023), "old": year <= 2017, "f2025": (year == 2018) | (year >= 2024)}
    frac = {}
    for k, m in kinds.items():  # rows run south to north, like the embeddings
        a = rasterize(list(geo[m]), (side // 10, side // 10), transform=Affine(10, 0, prep.X0, 0, 10, prep.Y0), dtype="u1")
        for c in (320, 640):
            q, z = c // 10, side // c
            frac[k, c] = a.reshape(z, q, z, q).mean((1, 3), dtype="f4")
    for c in (320, 640):
        z = side // c
        x, y = np.meshgrid(prep.X0 + (np.arange(z) + .5) * c, prep.Y0 + (np.arange(z) + .5) * c)
        lon, lat = (np.array(v).reshape(z, z) for v in transform(prep.CRS, "EPSG:4326", x.ravel(), y.ravel()))
        inside = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
        zero = np.zeros((z, z), "f4")
        np.savez(f"data/labels_{c}.npz", inside=inside, new=frac["new", c], old=frac["old", c],
                 f2025=frac["f2025", c], f2026=zero, loss=zero)
    print("polygons in Spain", len(geo), {k: int(m.sum()) for k, m in kinds.items()})


def test(cell=320):
    from search import SEEDS, Grid, references
    g = Grid(cell)
    ref = references(g)
    print(AREA, ref, flush=True)
    usable = np.flatnonzero(g.inside & ~g.ign)
    e0, e1 = g.vectors(g.row[usable])
    d = e1 - e0
    size = np.linalg.norm(d, axis=1)
    other = (size >= np.quantile(size, .9)) & g.neg.flat[usable] & (g.new.flat[usable] == 0) & (g.old.flat[usable] == 0)
    in_a = g.half_a.flat[usable]
    at = np.full(g.inside.size, -1)
    at[usable] = np.arange(len(usable))
    target_a, other_a = at[g.examples()], np.flatnonzero(other & in_a)
    b = ~in_a
    cand, db, strong_b, other_b = usable[b], d[b], (g.pos & (g.new >= .2)).flat[usable][b], other[b]
    print("examples", len(target_a), "graded targets", strong_b.sum(), "graded look-alikes", other_b.sum(), flush=True)
    out = [dict(ref, area=AREA)]
    for n in (1, 5, 20):
        dt = [target_a[np.random.default_rng(2000 + s).choice(len(target_a), n, replace=False)] for s in range(SEEDS)]
        do = [other_a[np.random.default_rng(5000 + s).choice(len(other_a), n, replace=False)] for s in range(SEEDS)]
        m, f = (np.stack([d[i].mean(0) for i in k]) for k in (dt, do))
        s = db @ m.T
        lean = s / np.linalg.norm(m, axis=1) - db @ f.T / np.linalg.norm(f, axis=1)
        look = e1[b] @ np.stack([e1[i].mean(0) for i in dt]).T
        for name, sc in (("looks like today", look), ("change", s), ("change, look-alikes dropped", np.where(lean > 0, s, -np.inf))):
            with ThreadPoolExecutor(4) as t:
                picks = list(t.map(lambda k: g.pick(cand, sc[:, k]), range(SEEDS)))
            h = [g.pos.flat[p] for p in picks]
            r = {f"top{k}": [int(x[:k].sum()) for x in h] for k in (10, 20, 50)}
            out.append(dict(n=n, method=name, picks=[[int(v) for v in p] for p in picks], **r))
            print(n, f"{name:28}", {k: (float(np.median(v)), min(v)) for k, v in r.items()}, flush=True)
        said = lean > 0
        r = dict(targets=said[strong_b].mean(0).tolist(), others=(~said[other_b]).mean(0).tolist())
        out.append(dict(n=n, method="label", **r))
        print(n, "named correctly", {k: (round(float(np.median(v)), 3), round(min(v), 3)) for k, v in r.items()}, flush=True)
    json.dump(out, open(f"data/out/second_case_{cell}.json", "w"))


if __name__ == "__main__":
    prepare() if sys.argv[1] == "prep" else test()
