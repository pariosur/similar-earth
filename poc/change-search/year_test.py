"""Can AlphaEarth tell which year a place changed? Usage: year_test.py test spain|peru
Fixed before the first run:
- Places: 320 m cells with at least 20% new target, in random order, each more than 5 km from the others.
- True year: the year that half of the cell's new area had appeared, from the mining map or the solar map.
- Guess: put each year on the line from 2018 to 2025. The change year is the first one past the halfway point that stays past it.
- Pass: right or one year off at least 80% of the time in both areas."""
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq

import second_case
import prep
from search import LUT, mosaic

CELL, YEARS = 320, range(2018, 2026)
AREA, SIDE = second_case.AREA, prep.NT * prep.TILE // CELL
t = pq.read_table(second_case.ROOT + "/data/aef_index.parquet")
t = t.filter(pc.equal(t["utm_zone"], "30N" if AREA == "spain" else "19S"))
w, s, e, n = prep.REGION
jobs = [(r, CELL) for r in t.select(["path", "year", "utm_west", "utm_south", "wgs84_west", "wgs84_south", "wgs84_east",
                                     "wgs84_north"]).to_pylist()
        if r["year"] in YEARS and r["wgs84_west"] < e and r["wgs84_east"] > w and r["wgs84_south"] < n and r["wgs84_north"] > s]
with ThreadPoolExecutor(16) as ex:
    list(ex.map(prep.fetch_tile, jobs))

new_years = list(range(2019, 2026 if AREA == "peru" else 2025))
share = np.zeros((len(new_years), SIDE, SIDE), "f4")  # share of each cell that appeared in each year
if AREA == "spain":
    from rasterio.features import rasterize
    from rasterio.transform import Affine
    geo, year = second_case.polygons()
    for k, y in enumerate(new_years):
        a = rasterize(list(geo[year == y]), (SIDE * 32, SIDE * 32), transform=Affine(10, 0, prep.X0, 0, 10, prep.Y0), dtype="u1")
        share[k] = a.reshape(SIDE, 32, SIDE, 32).mean((1, 3))
else:
    import rasterio
    from rasterio.warp import transform_bounds
    pick = [(lambda p, y=y: p == y) if y < 2025 else (lambda p: (p >= 20251) & (p <= 20254)) for y in new_years]

    def tile(ij):
        x, y = prep.X0 + ij[0] * prep.TILE, prep.Y0 + ij[1] * prep.TILE
        a, b, c, d = transform_bounds(prep.CRS, "EPSG:4326", x, y, x + prep.TILE, y + prep.TILE)
        with rasterio.open("data/mining.tif") as ds:
            return ij, prep.average(ds, (a - .02, b - .02, c + .02, d + .02), pick, CELL, 256, 256, x, y)
    with ThreadPoolExecutor(6) as ex:
        for (i, j), a in ex.map(tile, [(i, j) for i in range(prep.NT) for j in range(prep.NT)]):
            share[:, j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = a

total = share.sum(0)
order = np.random.default_rng(0).permutation(np.flatnonzero((total >= .2) & np.load("data/labels_320.npz")["inside"]))
places = []
for f in order:  # more than 5 km apart
    r, c = divmod(int(f), SIDE)
    if all((r - a) ** 2 + (c - b) ** 2 > (5000 / CELL) ** 2 for a, b in places):
        places.append((r, c))
r, c = np.array(places).T
emb, ok = [], np.ones(len(r), bool)
for y in YEARS:
    v = mosaic(CELL, y)[r, c]
    ok &= (v != -128).all(1)
    v = LUT[v.astype("i2") + 128]
    emb.append(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9))
emb, r, c = np.array(emb)[:, ok], r[ok], c[ok]
part = share[:, r, c]
truth = np.array(new_years)[(np.cumsum(part, 0) >= part.sum(0) / 2).argmax(0)]
line = emb[-1] - emb[0]
far = ((emb - emb[0]) * line).sum(-1) / (line ** 2).sum(-1)
past = far >= .5
stays = np.logical_and.accumulate(past[::-1], 0)[::-1]
guess = np.array(YEARS)[stays.argmax(0)]
off = guess - truth
common = np.bincount(truth).argmax()
best_fixed = max(np.mean(np.abs(y - truth) <= 1) for y in new_years)
print(f"{AREA}: {len(truth)} places. exact {np.mean(off == 0):.0%}, within 1 year {np.mean(np.abs(off) <= 1):.0%}, "
      f"always guessing the same year at best {best_fixed:.0%}")
print("  years off:", {int(k): int((off == k).sum()) for k in np.unique(off)}, "| true years:", {int(y): int((truth == y).sum()) for y in new_years})
for since in (2020, 2021, 2022, 2023):
    a, b = guess >= since, truth >= since
    print(f"  'since {since}': shown places that belong {np.mean(b[a]):.0%}, belonging places that are shown {np.mean(a[b]):.0%} "
          f"(without the filter {np.mean(b):.0%} belong)")
json.dump(dict(truth=truth.tolist(), guess=guess.tolist(), far=far.T.round(3).tolist(), cell=[[int(a), int(b)] for a, b in zip(r, c)]),
          open("data/out/year_test.json", "w"))
