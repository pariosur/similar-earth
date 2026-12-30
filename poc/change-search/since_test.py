"""Can Gemini tell from a 2020 picture whether a place was already built before 2021? Run year_test.py for both areas first.
Fixed before the first run: per area, 30 places the map dates to 2019 or 2020 and 30 it dates to 2021 or later, drawn at
random. "unsure" counts as wrong. Pass = right for at least 80% of the 60 places in both areas. Always giving one answer scores 50%."""
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw
from rasterio.warp import transform

from judge import ROOT, bill, judge, picture

AREAS = {"spain": ("a solar farm", "data/spain/data/out/", "EPSG:32630", 172320, 4014080),
         "peru": ("a gold mine", "data/out/", "EPSG:32719", 90400, 8443520)}
ASK = """These are two satellite pictures of the same place, about 2.5 km wide, 10 m per pixel. The first is from {a}, the second from {b}. The yellow box is 320 m wide.
By the second date, {what} covers the yellow box or part of it.
Question: was at least half of that part already there in the first picture?
Colours can differ because of light, season and crops. Judge the shapes and what the ground is used for.
Answer "unsure" only when the pictures are too cloudy or unclear to tell."""

jobs = []
for area, (what, out, crs, x0, y0) in AREAS.items():
    d = json.load(open(out + "year_test.json"))
    truth, cell, rng = np.array(d["truth"]), np.array(d["cell"]), np.random.default_rng(0)
    for group in (np.flatnonzero(truth <= 2020), np.flatnonzero(truth >= 2021)):
        for i in rng.choice(group, 30, replace=False):
            lon, lat = transform(crs, "EPSG:4326", [x0 + (cell[i][1] + .5) * 320], [y0 + (cell[i][0] + .5) * 320])
            jobs.append((area, what, lon[0], lat[0], int(truth[i])))
with ThreadPoolExecutor(20) as ex:
    got = list(ex.map(lambda j: judge(j[2], j[3], j[1], 2020, 2025, ASK, "there_"), jobs))
for area in AREAS:
    t, a = np.array([(j[4], g["answer"]) for j, g in zip(jobs, got) if j[0] == area], dtype=object).T
    old = t <= 2020
    ok = a == np.where(old, "yes", "no")
    print(f"{area}: right {ok.sum()}/60 = {ok.mean():.0%} {'PASS' if ok.mean() >= .8 else 'FAIL'} | older hidden {ok[old].sum()}/30 | "
          f"newer kept {ok[~old].sum()}/30 | unsure {(a == 'unsure').sum()}")
    print("   right by map year:", {int(y): f"{ok[t == y].sum()}/{(t == y).sum()}" for y in np.unique(t)})
    keep = a == "no"
    print(f"   places kept that belong {np.mean(~old[keep]):.0%} (50% without the check)")
print(f"cost this run ${bill[0]:.2f}, each ${np.mean([g['cost'] for g in got]):.4f}")
wrong = [(j, g) for j, g in zip(jobs, got) if g["answer"] != ("yes" if j[4] <= 2020 else "no")]
json.dump(wrong, open(ROOT + "since_wrong.json", "w"))
for area in AREAS:
    w = [x for x in wrong if x[0][0] == area][:20]
    im = Image.new("RGB", (4 * 412, 5 * 222), "white")
    for k, (j, g) in enumerate(w):
        x, y = k % 4 * 412, k // 4 * 222
        for n, yr in enumerate((2020, 2025)):
            im.paste(picture(j[2], j[3], yr).resize((203, 203)), (x + n * 204, y + 16))
        ImageDraw.Draw(im).text((x + 2, y + 2), f"{k + 1}. map {j[4]}, Gemini already there: {g['answer']}", fill="black")
    im.save(f"{ROOT}since_wrong_{area}.png")
