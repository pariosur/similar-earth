"""Load the 2018 to 2025 change of every 320 m land square into BigQuery.

Usage: load.py step               once: the step size used to store changes as whole numbers, from a sample of the world
       load.py build AREA [ZONES] write parquet files under change/data/AREA/, picks up where it stopped
       load.py send AREA [ZONES]  load them into change.AREA, safe to run again
       load.py sample AREA        make change.AREA_sample
       load.py small AREA         make change.AREA_small, for searches with no country in them
AREA is south_america, southeast_asia (Thailand, Vietnam, Laos and Cambodia, to test on an area nothing was tuned on) or world.

id = zone * 2^40 + row * 2^20 + column, with 100 added to southern zones. Rows and columns count 320 m squares from the
zone's origin. c0 to c7 hold 8 numbers each, one byte per number, first number lowest, stored as value + 128.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import Affine
from rasterio.warp import transform

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="6", GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_TIMEOUT="60",
                  GDAL_NUM_THREADS="1")
warnings.filterwarnings("ignore", category=rasterio.errors.NotGeoreferencedWarning)  # from rasterize, which has no file
HERE = os.path.dirname(os.path.abspath(__file__)) + "/data/"
INDEX = "https://storage.googleapis.com/alphaearth_foundations/satellite_embedding/v1/annual/aef_index.parquet"
LAND = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_10m_admin_0_countries.geojson"
PROJECT, DATASET = "tierra-ai", "change"
BEFORE, AFTER = 2018, 2025
N, CELL = 256, 320  # squares on one side of a file, metres on one side of a square
FINE = 0.001  # degrees, the grid used to look up countries
BOX = {"south_america": (-82, -56, -34, 13), "southeast_asia": (97, 5, 110, 24)}  # west, south, east, north
CHUNK = 64  # files per year in one parquet file, about 4 million rows
READERS = 24


def get(url):
    path = HERE + url.rsplit("/", 1)[1]
    if not os.path.exists(path):
        urllib.request.urlretrieve(url, path + ".part")
        os.replace(path + ".part", path)
    return path


def countries():
    """Polygons with the same country numbers as search_metadata.bin: position in Natural Earth, from 1.
    That file leaves out everything Natural Earth gives the code -99, France and Norway included. Those are added at the end."""
    parts, ids, names, late = [], [], [], []

    def add(f, code):
        p = f["properties"]
        a2 = next((c for c in (p["ISO_A2_EH"], p["ISO_A2"]) if c != "-99"), "")
        names.append(dict(id=len(names) + 1, code=code, a2=a2, name=p["NAME"], continent=p["CONTINENT"]))
        g = shapely.get_parts(shapely.geometry.shape(f["geometry"]))
        parts.extend(g)
        ids.extend([len(names)] * len(g))
    for f in json.load(open(get(LAND)))["features"]:
        if f["properties"]["ISO_A3"] == "-99":
            late.append(f)
        else:
            add(f, f["properties"]["ISO_A3"])
    for f in late:
        add(f, f["properties"]["ADM0_A3"])
    return np.array(parts), np.array(ids), names


def pairs(area):
    """Files that exist for both years, as {(crs, west, south): {year: row}}."""
    cols = ["path", "year", "crs", "utm_zone", "utm_west", "utm_south", "wgs84_west", "wgs84_south", "wgs84_east", "wgs84_north"]
    t = pq.read_table(get(INDEX), columns=cols)
    f = pc.field
    keep = f("year").isin([BEFORE, AFTER])
    if area in BOX:
        w, s, e, n = BOX[area]
        keep = keep & (f("wgs84_west") < e) & (f("wgs84_east") > w) & (f("wgs84_south") < n) & (f("wgs84_north") > s)
    out = {}
    for r in t.filter(keep).to_pylist():
        out.setdefault((r["crs"], r["utm_west"], r["utm_south"]), {})[r["year"]] = r
    both = {k: v for k, v in out.items() if len(v) == 2}
    print(area, len(both), "files for both years,", len(out) - len(both), "for one year only", flush=True)
    return both


def read(row):
    """Unit vectors, NaN where there is no data. Rows run south to north."""
    for k in range(4):
        try:
            with rasterio.open("/vsicurl/" + row["path"].replace("gs://", "https://storage.googleapis.com/"), overview_level=4) as ds:
                assert ds.shape == (N, N) and ds.transform.e == CELL, (row["path"], ds.shape, ds.transform)
                a = ds.read()
            break
        except rasterio.errors.RasterioIOError:
            if k == 3:
                raise
            time.sleep(2 ** k)
    v = (a / np.float32(127.5)) ** 2 * np.sign(a)
    v /= np.maximum(np.linalg.norm(v, axis=0), 1e-9)
    v[:, (a == -128).any(0)] = np.nan
    return v


def owner(q, polys, ids, tree):
    """Country of each square, 0 where the square is not land or belongs to the next zone's files."""
    zone, south = int(q["utm_zone"][:-1]), q["utm_zone"][-1] == "S"
    x, y = np.meshgrid(q["utm_west"] + (np.arange(N) + .5) * CELL, q["utm_south"] + (np.arange(N) + .5) * CELL)
    lon, lat = (np.array(v).reshape(N, N) for v in transform(q["crs"], "EPSG:4326", x.ravel(), y.ravel()))
    mine = (lon >= zone * 6 - 186) & (lon < zone * 6 - 180) & ((lat < 0) == south)
    if not mine.any():
        return None
    w, s, e, n = lon[mine].min() - .01, lat[mine].min() - .01, lon[mine].max() + .01, lat[mine].max() + .01
    box = shapely.box(w, s, e, n)
    hit = np.sort(tree.query(box, "intersects"))
    if not len(hit):
        return None
    shape = int((n - s) / FINE) + 1, int((e - w) / FINE) + 1
    cut = [(g, i) for g, i in zip(shapely.clip_by_rect(polys[hit], w, s, e, n), ids[hit]) if not g.is_empty]
    if not cut:
        return None
    # all_touched keeps coastal squares whose centre is just offshore
    m = rasterize(cut, shape, transform=Affine(FINE, 0, w, 0, -FINE, n), dtype="uint16", all_touched=True)
    r = np.clip(((n - lat) / FINE).astype(int), 0, shape[0] - 1)
    c = np.clip(((lon - w) / FINE).astype(int), 0, shape[1] - 1)
    return np.where(mine, m[r, c], 0)


def tile(q, land, wanted, step):
    who = owner(q[AFTER], *land)
    if who is None:
        return None
    if wanted is not None:
        who = np.where(np.isin(who, wanted), who, 0)
    if not who.any():
        return None
    d = read(q[AFTER]) - read(q[BEFORE])
    r, c = np.nonzero((who > 0) & np.isfinite(d[0]))
    if not len(r):
        return None
    v = np.clip(np.rint(d[:, r, c].T / step), -127, 127).astype("i2") + 128
    packed = v.astype("u1").reshape(-1, 8, 8).copy().view("<i8")[..., 0]
    z = q[AFTER]
    zone = int(z["utm_zone"][:-1]) + 100 * (z["utm_zone"][-1] == "S")
    x0, y0 = (z["utm_west"] - 160) / CELL, z["utm_south"] / CELL
    assert x0 == int(x0) and y0 == int(y0) and x0 >= 0 and y0 >= 0, z
    row, col = r.astype("i8") + int(y0), c.astype("i8") + int(x0)
    size = np.rint(np.linalg.norm(d[:, r, c], axis=0) * 1000).astype("i8")
    return pa.table(dict(id=(zone << 40) + (row << 20) + col, country=who[r, c].astype("i8"),
                         size=size,
                         **{f"c{i}": packed[:, i] for i in range(8)}))


def step_size():
    """One step for every number: the 99.99th percentile of all changes, over 127."""
    path = HERE + "step.json"
    if os.path.exists(path):
        return json.load(open(path))["step"]
    p, i, _ = countries()
    land, both = (p, i, shapely.STRtree(p)), list(pairs("world").values())
    pick = [both[k] for k in np.random.default_rng(0).permutation(len(both))[:150]]

    def one(q):
        who = owner(q[AFTER], *land)
        if who is None or not who.any():
            return np.zeros(0, "f4")
        d = np.abs(read(q[AFTER]) - read(q[BEFORE]))[:, who > 0]
        return d[:, np.isfinite(d[0])][:, ::4].ravel()
    with ThreadPoolExecutor(READERS) as ex:
        a = np.concatenate(list(ex.map(one, pick)))
    top = float(np.quantile(a, .9999))
    json.dump(dict(step=top / 127, top=top, numbers=len(a), files=len(pick)), open(path, "w"))
    print("step", top / 127, "largest kept", top, "largest seen", a.max(), "from", len(a), "numbers")
    return top / 127


def build(area, *only):
    step = step_size()
    p, i, names = countries()
    json.dump(names, open(HERE + "countries.json", "w"), ensure_ascii=False)
    land = (p, i, shapely.STRtree(p))
    # Natural Earth counts French Guiana as France, and the box around South America holds no other part of it
    wanted = {"world": None, "south_america": [n["id"] for n in names if n["continent"] == "South America" or n["a2"] == "FR"],
              "southeast_asia": [n["id"] for n in names if n["a2"] in ("TH", "VN", "LA", "KH")]}[area]
    both, zones = pairs(area), {}
    for k in sorted(both):
        zones.setdefault(both[k][AFTER]["utm_zone"], []).append(both[k])
    os.makedirs(HERE + area, exist_ok=True)
    t0, rows = time.time(), 0
    with ThreadPoolExecutor(READERS) as ex:
        for z in only or sorted(zones):
            for k in range(0, len(zones[z]), CHUNK):
                out = f"{HERE}{area}/{z}_{k // CHUNK:03}.parquet"
                if os.path.exists(out):
                    continue
                t = [x for x in ex.map(lambda q: tile(q, land, wanted, step), zones[z][k:k + CHUNK]) if x is not None]
                t = pa.concat_tables(t).sort_by("country") if t else None
                if t is None:
                    continue
                pq.write_table(t, out + ".part", compression="zstd", use_dictionary=["country"])
                os.replace(out + ".part", out)
                rows += len(t)
                print(f"{time.time() - t0:5.0f}s {out.rsplit('/', 1)[1]} {len(t):,} rows, {rows:,} in all", flush=True)


def send(area, *zones):
    subprocess.run(["bq", f"--project_id={PROJECT}", "--location=US", "mk", "-f", "--dataset", f"{PROJECT}:{DATASET}"], check=True, stdout=subprocess.DEVNULL)

    def bq(*args):
        r = subprocess.run(["bq", f"--project_id={PROJECT}", "--location=US", *args], capture_output=True, text=True)
        return r.returncode == 0, (r.stdout + r.stderr)[-400:]

    def one(name):
        """A job name runs once, so nothing loads twice. A failed one needs a new name: BigQuery turns loads away when they come too fast."""
        for k in range(1, 9):
            job = f"load_{area}_{name.split('.')[0]}_v{k}"
            ok, said = bq("wait", job)
            if not ok and "Not found" in said:
                ok, said = bq(f"--job_id={job}", "load", "--source_format=PARQUET", "--clustering_fields=country",
                              f"{DATASET}.{area}", f"{HERE}{area}/{name}")
                if not ok:
                    time.sleep(5 * k)
            if ok:
                return name, True, ""
        return name, False, said
    names = sorted(f for f in os.listdir(HERE + area) if f.endswith(".parquet") and (not zones or f.split("_")[0] in zones))
    t0, failed = time.time(), []
    with ThreadPoolExecutor(4) as ex:
        for name, ok, said in ex.map(one, names):
            print(f"{time.time() - t0:5.0f}s {name} {'ok' if ok else said}", flush=True)
            failed += [name] * (not ok)
    if failed:
        sys.exit(f"{len(failed)} files did not load: {' '.join(failed)}")


def query(sql):
    subprocess.run(["bq", f"--project_id={PROJECT}", "--location=US", "query", "--use_legacy_sql=false", "--format=none",
                    f"--maximum_bytes_billed={150 * 10 ** 9}", sql], check=True)


def small(area):
    """The 10% that changed most in each country. Taken over the whole world, cropland that changes every year would crowd out the rest."""
    query(f"""create or replace table {DATASET}.{area}_small cluster by country as
select t.* from {DATASET}.{area} t
join (select country, approx_quantiles(size, 10)[offset(9)] as big from {DATASET}.{area} group by country) q using (country)
where size >= big""")


def sample(area):
    """2,000 random squares per country from the small table, the first wrong examples of every search. Run small first."""
    query(f"""create or replace table {DATASET}.{area}_sample cluster by country as
select id, country, {", ".join(f"c{i}" for i in range(8))} from {DATASET}.{area}_small
where true qualify row_number() over (partition by country order by rand()) <= 2000""")


def mapped():
    """Things on OpenStreetMap that are at least 150 m across and may be new since mid-2018, from Overture's copy in BigQuery.
    Overture comes out every month. Run this again after a new one, for about 21 cents and 10 minutes. It has no buildings, so warehouses come from the map server."""
    first = f"""(starts_with(record, 'w') and safe_cast(regexp_extract(record, r'\\d+') as int64) > {600_000_000}
      or starts_with(record, 'r') and safe_cast(regexp_extract(record, r'\\d+') as int64) > {8_300_000}
      or exists(select 1 from unnest(tags) t where regexp_contains(t, r'^start_date=(2019|202\\d)')))"""
    parts = " union all ".join(f"""select names.primary as name, sources.list[safe_offset(0)].element.record_id as record,
      array(select concat(key, '=', value) from unnest(source_tags.key_value)) as tags, bbox.xmin as west, bbox.ymin as south, bbox.xmax as east, bbox.ymax as north
      from `bigquery-public-data.overture_maps.{t}` where sources.list[safe_offset(0)].element.dataset = 'OpenStreetMap'""" for t in ("land_use", "infrastructure", "water"))
    query(f"""create or replace table {DATASET}.mapped cluster by country as
with a as ({parts}),
b as (select *, (west + east) / 2 as lon, (south + north) / 2 as lat from a
      where {first} and st_distance(st_geogpoint(west, south), st_geogpoint(east, north)) between 150 and 100000),
c as (select country, geometry from `bigquery-public-data.overture_maps.division_area` where subtype = 'country')
select any_value(b).*, any_value(c.country) as country from b join c on st_intersects(c.geometry, st_geogpoint(b.lon, b.lat)) group by b.record""")


if __name__ == "__main__":
    os.makedirs(HERE, exist_ok=True)
    {"step": step_size, "build": build, "send": send, "sample": sample, "small": small, "mapped": mapped}[sys.argv[1]](*sys.argv[2:])
