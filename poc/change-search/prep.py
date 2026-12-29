"""Download the embeddings and masks, then build the labels. Results are cached under data/."""
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq
import rasterio
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform, transform_bounds
from rasterio.windows import from_bounds

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="5",
                  GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_TIMEOUT="300")

REGION = (-72.0, -13.4, -68.6, -9.85)  # west, south, east, north
CRS = "EPSG:32719"
TILE = 81920  # metres on one side of an embedding file
X0, Y0, NT = 90400, 8443520, 6  # south-west corner and size, in tiles, of the working square
CELLS = {80: 2, 320: 4, 640: 5, 1280: 6, 2560: 7}  # metres -> rasterio overview_level
GCS = "https://storage.googleapis.com/"
INDEX = "alphaearth_foundations/satellite_embedding/v1/annual/aef_index.parquet"
MINING = "https://data.source.coop/earthgenome/amazon-mining-watch/amazon_basin_mining_scar_masks.tif"
HANSEN = "earthenginepartners-hansen/GFC-2025-v1.13/Hansen_GFC-2025-v1.13_lossyear_%s.tif"
HANSEN_TILES = ("00N_080W", "00N_070W", "10S_080W", "10S_070W")
FRACS = ("new", "old", "f2025", "f2026", "loss")


def download(url, path):
    if not os.path.exists(path):
        urllib.request.urlretrieve(url, path + ".part")
        os.replace(path + ".part", path)


def tiles():
    t = pq.read_table("data/aef_index.parquet")
    t = t.filter(pc.equal(t["utm_zone"], "19S"))
    w, s, e, n = REGION
    return [r for r in t.select(["path", "year", "utm_west", "utm_south", "wgs84_west", "wgs84_south",
                                 "wgs84_east", "wgs84_north"]).to_pylist()
            if r["wgs84_west"] < e and r["wgs84_east"] > w and r["wgs84_south"] < n and r["wgs84_north"] > s]


def tile_file(year, cell, x, y):
    return f"data/emb/{year}_{cell}_{int(x)}_{int(y)}.npy"


def fetch_tile(job):
    r, cell = job
    out = tile_file(r["year"], cell, r["utm_west"], r["utm_south"])
    if os.path.exists(out):
        return
    url = "/vsicurl/" + r["path"].replace("gs://", GCS)
    with rasterio.open(url) as ds:  # full-resolution header: check the orientation before trusting it
        t = ds.transform
        assert ds.crs.to_string() == CRS and (t.a, t.e) == (10, 10), (url, t)
        assert (t.c, t.f) == (r["utm_west"], r["utm_south"]), (url, t)
    with rasterio.open(url, overview_level=CELLS[cell]) as ds:
        a = ds.read()
    assert a.shape == (64, TILE // cell, TILE // cell), a.shape
    np.save(out + ".part.npy", np.moveaxis(a, 0, -1))  # rows run south to north
    os.replace(out + ".part.npy", out)


def average(src, box, pick, cell, nx, ny, x, y):
    """Share of each cell covered by pick(pixels). Rows come back south to north."""
    win = from_bounds(*box, src.transform).round_offsets().round_lengths()
    px = src.read(1, window=win, boundless=True, fill_value=0)
    out = np.zeros((len(pick), ny, nx), "f4")
    for i, f in enumerate(pick):
        reproject(f(px).astype("f4"), out[i], src_transform=src.window_transform(win), src_crs=src.crs,
                  dst_transform=from_origin(x, y + ny * cell, cell, cell), dst_crs=CRS,
                  resampling=Resampling.average)
    return out[:, ::-1]


def label_tile(job):
    i, j = job
    x, y = X0 + i * TILE, Y0 + j * TILE
    m = 0.02
    w, s, e, n = transform_bounds(CRS, "EPSG:4326", x, y, x + TILE, y + TILE)
    box = (w - m, s - m, e + m, n + m)
    res = {}
    with rasterio.open("data/mining.tif") as ds:
        pick = [lambda p: (p >= 2019) & (p <= 2024), lambda p: p == 2018,
                lambda p: (p >= 20251) & (p <= 20254), lambda p: p >= 20261]
        for c in CELLS:
            res[c] = average(ds, box, pick, c, TILE // c, TILE // c, x, y)
    for c in CELLS:
        loss = np.zeros((1, TILE // c, TILE // c), "f4")
        for t in HANSEN_TILES:  # outside a tile the read is 0, so partial shares add up
            with rasterio.open(f"data/hansen_{t}.tif") as ds:
                b = ds.bounds
                if box[0] < b.right and box[2] > b.left and box[1] < b.top and box[3] > b.bottom:
                    loss += average(ds, box, [lambda p: (p >= 19) & (p <= 24)], c, TILE // c, TILE // c, x, y)
        res[c] = np.concatenate([res[c], loss])
    return i, j, res


def build_labels():
    if all(os.path.exists(f"data/labels_{c}.npz") for c in CELLS):
        return
    with ThreadPoolExecutor(6) as ex:
        parts = list(ex.map(label_tile, [(i, j) for i in range(NT) for j in range(NT)]))
    for c in CELLS:
        n = TILE // c
        full = np.zeros((len(FRACS), NT * n, NT * n), "f4")
        for i, j, res in parts:
            full[:, j * n:(j + 1) * n, i * n:(i + 1) * n] = res[c]
        xs = X0 + (np.arange(NT * n) + 0.5) * c
        ys = Y0 + (np.arange(NT * n) + 0.5) * c
        inside = np.empty((NT * n, NT * n), bool)
        for k, yy in enumerate(ys):
            lon, lat = map(np.array, transform(CRS, "EPSG:4326", xs, np.full(len(xs), yy)))
            inside[k] = (lon >= REGION[0]) & (lon <= REGION[2]) & (lat >= REGION[1]) & (lat <= REGION[3])
        np.savez(f"data/labels_{c}.npz", inside=inside, **dict(zip(FRACS, full)))


if __name__ == "__main__":
    os.makedirs("data/emb", exist_ok=True)
    download(GCS + INDEX, "data/aef_index.parquet")
    download(MINING, "data/mining.tif")
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(lambda t: download(GCS + HANSEN % t, f"data/hansen_{t}.tif"), HANSEN_TILES))
    want = {2018: CELLS, 2024: CELLS, 2025: (640, 2560)}
    jobs = [(r, c) for r in tiles() for c in want.get(r["year"], ())]
    jobs.sort(key=lambda j: -j[1])
    with ThreadPoolExecutor(16) as ex:
        for k, _ in enumerate(ex.map(fetch_tile, jobs), 1):
            if k % 20 == 0:
                print(k, "/", len(jobs), file=sys.stderr, flush=True)
    build_labels()
