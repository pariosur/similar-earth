"""Add lakes, rivers, waterfalls and shores to the "looks like" table. The app's grid left out every 2 km square whose middle is water,
5.8 million of them inside countries. The open sea stays out.

Usage: fill_looks.py read [ZONES]  average the 320 m squares of 2025 in each missing one, a file per UTM zone. Picks up where it stopped
       fill_looks.py pack          write them like load_looks.py does
       fill_looks.py send          make change.looks_water: the old table and these

Checked on December 30, 2026, on squares that the grid does have: Lake Louise, Iguazu, Madagascar and Tuscany. The same place is .986 to .998
alike both ways (cosine, median), and the square next to it .91 to .99.
"""
import json
import os
import subprocess
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

import load
import load_looks as L

OUT = load.HERE + "looks_water/"
ENOUGH = .5  # of a square must have data


def gaps():
    """The number of each missing square among the missing ones, or -1. And its country and temperature."""
    _, land, box = L.grid()
    country, temp = L.meta(land.shape)
    country = np.where(country == 0, L.missing(land.shape, box), country)
    gone = (country > 0) & ~land
    number = np.full(land.shape, -1, "i4")
    number[gone] = np.arange(gone.sum())
    return number, country[gone], temp[gone]


def read():
    number, country, _ = gaps()
    g, (h, w) = json.load(open(load.HERE + "looks.json")), number.shape
    cols = ["path", "year", "crs", "utm_zone", "utm_west", "utm_south", "wgs84_west", "wgs84_south", "wgs84_east", "wgs84_north"]
    zones = {}
    for q in pq.read_table(load.get(load.INDEX), columns=cols).to_pylist():
        a, b = (int((g["north"] - q[k]) / g["dlat"]) for k in ("wgs84_north", "wgs84_south"))
        c, d = (int((q[k] - g["west"]) / g["dlon"]) for k in ("wgs84_west", "wgs84_east"))
        if q["year"] == load.AFTER and (number[max(a, 0):max(b + 1, 0), max(c, 0):max(d + 1, 0)] >= 0).any():
            zones.setdefault(q["utm_zone"], []).append(q)
    os.makedirs(OUT + "zones", exist_ok=True)
    side = np.arange(load.N) * load.CELL + load.CELL / 2

    def one(q):
        x, y = np.meshgrid(q["utm_west"] + side, q["utm_south"] + side)
        lon, lat = (np.array(v) for v in load.transform(q["crs"], "EPSG:4326", x.ravel(), y.ravel()))
        r, c = np.floor((g["north"] - lat) / g["dlat"]).astype(int), np.floor((lon - g["west"]) / g["dlon"]).astype(int)
        k = np.where((r >= 0) & (r < h) & (c >= 0) & (c < w), number[r.clip(0, h - 1), c.clip(0, w - 1)], -1)
        if not (k >= 0).any():
            return None
        v = load.read(q).reshape(64, -1)
        ok = (k >= 0) & np.isfinite(v[0])
        u, back = np.unique(k[ok], return_inverse=True)
        return u, np.bincount(back, minlength=len(u)), np.stack([np.bincount(back, b, len(u)) for b in v[:, ok]], 1)
    t0, names = time.time(), sys.argv[2:] or sorted(zones, key=lambda z: -len(zones[z]))
    print(sum(map(len, zones.values())), "files in", len(zones), "zones", flush=True)
    with ThreadPoolExecutor(load.READERS) as ex:
        for i, z in enumerate(names):
            if os.path.exists(f"{OUT}zones/{z}.npz"):
                continue
            parts = [p for p in ex.map(one, zones[z]) if p and len(p[0])]
            u, back = np.unique(np.concatenate([p[0] for p in parts] or [np.zeros(0, int)]), return_inverse=True)
            n, total = np.zeros(len(u)), np.zeros((len(u), 64))
            np.add.at(n, back, np.concatenate([p[1] for p in parts] or [np.zeros(0)]))
            np.add.at(total, back, np.concatenate([p[2] for p in parts] or [np.zeros((0, 64))]))
            np.savez(f"{OUT}zones/{z}.part.npz", k=u, n=n, total=total.astype("f4"))
            os.replace(f"{OUT}zones/{z}.part.npz", f"{OUT}zones/{z}.npz")
            print(f"{time.time() - t0:5.0f}s {i + 1} of {len(names)}, zone {z}: {len(zones[z])} files, {len(u):,} squares", flush=True)


def pack():
    number, country, temp = gaps()
    with open(L.LAND, "rb") as f:
        head = f.read(568)
    scale, offset = np.frombuffer(head, "<f4", 64, 56), np.frombuffer(head, "<f4", 64, 312)
    n, total = np.zeros(len(country), "f4"), np.zeros((len(country), 64), "f4")
    for f in os.listdir(OUT + "zones"):
        z = np.load(OUT + "zones/" + f)
        n[z["k"]] += z["n"]
        total[z["k"]] += z["total"]
    r, c = np.nonzero(number >= 0)
    g = json.load(open(load.HERE + "looks.json"))
    whole = (g["dlat"] * 111320 / load.CELL) ** 2 * np.cos(np.radians(g["north"] - r * g["dlat"]))
    ok = n > whole * ENOUGH
    unit = total[ok] / np.linalg.norm(total[ok], axis=1, keepdims=True)
    v = (np.clip(np.rint((unit - offset) / scale), -127, 127) + 128).astype("u1")
    p, t = v.reshape(-1, 8, 8).copy().view("<i8")[..., 0], temp[ok].astype("i8")
    pq.write_table(pa.table(dict(id=r[ok].astype("i8") * number.shape[1] + c[ok], country=country[ok].astype("i8"), temp=pa.array(t, mask=t == -32768),
                                 **{f"c{i}": p[:, i] for i in range(8)})), OUT + "water.parquet", compression="zstd")
    print(f"{ok.sum():,} of {len(ok):,} squares have enough data")


def send():
    def bq(*args):
        subprocess.run(["bq", f"--project_id={load.PROJECT}", "--location=US", *args], check=True, stdin=subprocess.DEVNULL)
    bq("cp", "-f", "change.looks", "change.looks_water")
    bq("load", "--source_format=PARQUET", "change.looks_water", OUT + "water.parquet")


if __name__ == "__main__":
    warnings.filterwarnings("ignore", category=RuntimeWarning)
    globals()[sys.argv[1]]()
