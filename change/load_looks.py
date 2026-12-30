"""Build the "looks like" table from the app's own grid, so it ranks places the way the app does today.

Usage: load_looks.py build, then load.py send looks
id = row * width + column of the 2 km grid. c0 to c7 are packed as in load.py. temp is hundredths of a degree C, null if unknown.
"""
import json
import os
import struct
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

import load

HERE = os.path.dirname(os.path.abspath(__file__))
LAND, META = HERE + "/data/grid_land.bin", HERE + "/../data/search_metadata.bin"
ROWS = 512  # grid rows per file
OLD = 236  # countries in search_metadata.bin


def grid():
    """The land squares of grid.bin in grid order, the land mask, and the box. The file is grid.bin's header, its mask, then land only."""
    with open(LAND, "rb") as f:
        h = f.read(568)
    magic, version, bands, w, n = struct.unpack_from("<8sIIII", h)
    assert (magic, version, bands) == (b"TRGRID01", 1, 64)
    mask = np.fromfile(LAND, "u1", (w * n + 7) // 8, offset=568)
    land = np.unpackbits(mask)[:w * n].reshape(n, w).astype(bool)
    assert os.path.getsize(LAND) == 568 + len(mask) + int(land.sum()) * 64, "the copy is not complete"
    return np.memmap(LAND, "i1", "r", 568 + len(mask), (int(land.sum()), 64)), land, struct.unpack_from("<dddd", h, 24)


def meta(shape):
    with open(META, "rb") as f:
        assert struct.unpack("<8sII", f.read(16)) == (b"SESRCH01", shape[1], shape[0])
    m = np.memmap(META, np.dtype([("country", "<u2"), ("temp", "<i2")]), "r", 16, shape)
    return m["country"], m["temp"]


def missing(shape, box):
    """Countries the app's file leaves out, France and Norway included, on the same grid. 0 elsewhere."""
    from rasterio.features import rasterize
    from rasterio.transform import from_bounds
    polys, ids, _ = load.countries()
    late = ids > OLD
    return rasterize(zip(polys[late], ids[late].tolist()), shape, transform=from_bounds(*box, shape[1], shape[0]), dtype="uint16")


if __name__ == "__main__":
    data, land, box = grid()
    country, temp = meta(land.shape)
    extra = missing(land.shape, box)
    country = np.where(country == 0, extra, country)
    print("squares that had no country and now do:", int((land & (extra > 0) & (country == extra)).sum()))
    os.makedirs(HERE + "/data/looks", exist_ok=True)
    west, south, east, north = box
    json.dump(dict(height=land.shape[0], width=land.shape[1], west=west, north=north, dlon=(east - west) / land.shape[1],
                   dlat=(north - south) / land.shape[0]), open(HERE + "/data/looks.json", "w"))
    total = 0
    for a in range(0, len(land), ROWS):
        r, c = np.nonzero(land[a:a + ROWS])
        if not len(r):
            continue
        v = (data[total:total + len(r)].astype("i2") + 128).astype("u1")
        p = v.reshape(-1, 8, 8).copy().view("<i8")[..., 0]
        t = np.asarray(temp[a:a + ROWS])[r, c].astype("i8")
        table = pa.table(dict(id=(r.astype("i8") + a) * land.shape[1] + c, country=np.asarray(country[a:a + ROWS])[r, c].astype("i8"),
                              temp=pa.array(t, mask=t == -32768), **{f"c{i}": p[:, i] for i in range(8)}))
        pq.write_table(table, f"{HERE}/data/looks/{a:05}.parquet", compression="zstd")
        total += len(table)
    print(f"{total:,} land squares, grid {land.shape}, box {box}")
