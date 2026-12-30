"""Before and after picture sheets for the top 50. Usage: pictures.py CELL N_EXAMPLES | pictures.py test3 CELL
Imagery: Sentinel-2 cloudless by EOX IT Services GmbH (contains modified Copernicus Sentinel data), CC BY-NC-SA 4.0."""
import io
import json
import math
import os
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from rasterio.warp import transform

from prep import CRS
from search import Grid, best_method

URL = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-%d_3857/default/g/%d/%d/%d.jpg"
THUMB = 230


def tile(year, z, x, y):
    f = f"data/eox/{year}_{z}_{x}_{y}.jpg"
    if not os.path.exists(f):
        for k in range(4):
            try:
                b = urllib.request.urlopen(URL % (year, z, y, x), timeout=30).read()
                break
            except OSError:
                if k == 3:
                    raise
                time.sleep(2 ** k)
        tmp = f"{f}.{os.getpid()}.{time.time_ns()}"
        open(tmp, "wb").write(b)
        os.replace(tmp, f)
    return Image.open(f).convert("RGB")


def thumb(year, lon, lat, cell):
    z, span = (13, 4500) if cell > 1280 else (14, 2500)
    n = 256 * 2 ** z
    px = (lon + 180) / 360 * n
    py = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    mpp = 40075016.7 * math.cos(math.radians(lat)) / n
    h = span / mpp / 2
    x0, y0 = int((px - h) // 256), int((py - h) // 256)
    x1, y1 = int((px + h) // 256), int((py + h) // 256)
    im = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            im.paste(tile(year, z, x, y), ((x - x0) * 256, (y - y0) * 256))
    cx, cy = px - x0 * 256, py - y0 * 256
    im = im.crop([round(v) for v in (cx - h, cy - h, cx + h, cy + h)]).resize((THUMB, THUMB))
    r = cell / span * THUMB / 2
    ImageDraw.Draw(im).rectangle([THUMB / 2 - r, THUMB / 2 - r, THUMB / 2 + r, THUMB / 2 + r], outline="yellow")
    return im


def sheet(name, cell, picks, label):
    g = Grid(cell, load=False)
    lon, lat = transform(CRS, "EPSG:4326", *g.xy(np.array(picks)))
    with ThreadPoolExecutor(8) as ex:
        ims = list(ex.map(lambda k: [thumb(y, lon[k], lat[k], cell) for y in (2018, 2024)], range(len(picks))))
    w, h = 2 * THUMB + 12, THUMB + 20
    for part in range(0, len(picks), 25):
        out = Image.new("RGB", (5 * w, 5 * h), "white")
        d = ImageDraw.Draw(out)
        for k in range(part, min(part + 25, len(picks))):
            x, y = (k - part) % 5 * w, (k - part) // 5 * h
            text = label(g, picks[k])
            d.text((x + 2, y + 4), f"{k + 1} {text} {lat[k]:.4f},{lon[k]:.4f}",
                   fill="green" if text.startswith(("HIT", "new")) else "red")
            for i, im in enumerate(ims[k]):
                out.paste(im, (x + i * (THUMB + 2), y + 20))
        out.save(f"pictures/{name}_{part + 1}-{part + 25}.png")
    print(name, "done")


def verdict(g, f):
    if g.pos.flat[f]:
        return "HIT"
    return f"MISS old{g.old.flat[f]:.0%} new{g.new.flat[f]:.1%} loss{g.loss.flat[f]:.0%}"


if __name__ == "__main__":
    os.makedirs("data/eox", exist_ok=True)
    os.makedirs("pictures", exist_ok=True)
    if sys.argv[1] == "test3":
        cell = int(sys.argv[2])
        r = json.load(open(f"data/out/test3_{cell}.json"))
        group = dict(zip(r["picks"], r["group"]))
        sheet(f"test3_{cell}m", cell, r["picks"], lambda g, f: group[f])
    else:  # the draw whose hits are closest to the median, lowest seed first
        cell, n = int(sys.argv[1]), int(sys.argv[2])
        m = best_method(cell)
        rs = [r for r in json.load(open(f"data/out/test1_{cell}.json")) if r["method"] == m and r["n"] == n]
        med = np.median([r["hits"] for r in rs])
        r = min(rs, key=lambda r: (abs(r["hits"] - med), r["seed"]))
        print(cell, m, "seed", r["seed"], "hits", r["hits"])
        sheet(f"test1_{cell}m_{n}ex", cell, r["picks"], verdict)
