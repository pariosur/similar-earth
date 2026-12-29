"""Is a cheaper Gemini good enough as the judge? Usage: JUDGE_MODEL=gemini-3.1-flash-lite judge_compare.py
Same places and saved pictures as the Gemini Flash run. Fixed before the first run: pass = within 3 points of Flash
against the maps in both regions, and in gemini_loop.py a median top 20 at most 1 place worse."""
import glob
import json
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from rasterio.warp import transform

from judge import MODEL, ROOT, judge

BASE = "gemini-3.8-flash"
AREAS = {"a-solar-farm": ("spain", "data/spain/data/labels_320.npz", "EPSG:32630", 172320, 4014080),
         "a-gold-mine": ("peru", "data/labels_320.npz", "EPSG:32719", 90400, 8443520)}
for what, (area, labels, crs, x0, y0) in AREAS.items():
    z = np.load(labels)
    new, near = z["new"], z["new"] + z["old"] + z["f2025"] + z["f2026"]
    rows = []
    for f in glob.glob(f"{ROOT}answer_{BASE}_{what}_*.json"):
        lon, lat = map(float, re.search(r"_(-?[\d.]+)_(-?[\d.]+)\.json$", f).groups())
        x, y = transform("EPSG:4326", crs, [lon], [lat])
        r, c = int((y[0] - y0) // 320), int((x[0] - x0) // 320)
        if not (0 <= r < new.shape[0] and 0 <= c < new.shape[1]):
            continue
        rows.append((lon, lat, "yes" if new[r, c] >= .05 else "no" if near[r, c] < .005 else "", json.load(open(f))["answer"]))
    with ThreadPoolExecutor(12) as ex:
        mine = list(ex.map(lambda p: judge(p[0], p[1], what.replace("-", " ")), rows))
    m, base, ans = np.array([r[2] for r in rows]), np.array([r[3] for r in rows]), np.array([o["answer"] for o in mine])
    ok = m != ""
    print(f"{area} {MODEL}: places {len(rows)}, graded {ok.sum()}")
    for n, a in ((BASE, base), (MODEL, ans)):
        print(f"  {n:22} right {np.mean(a[ok] == m[ok]):.1%} | mines or farms found {np.mean(a[m == 'yes'] == 'yes'):.1%} | "
              f"others rejected {np.mean(a[m == 'no'] == 'no'):.1%} | unsure {np.sum(a == 'unsure')}")
    print(f"  same answer as Flash {np.mean(ans == base):.1%} | cost each ${np.mean([o['cost'] for o in mine]):.5f} | "
          f"seconds {np.median([o['seconds'] for o in mine]):.1f}", flush=True)
    diff = [(r[0], r[1], r[2] or "unclear", r[3], o["answer"], o["change"]) for r, o in zip(rows, mine) if r[3] != o["answer"]]
    json.dump(diff, open(f"{ROOT}diff_{MODEL}_{area}.json", "w"))
