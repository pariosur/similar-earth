"""Grade the examples a web-only agent found, then search from them. Usage: agent_case.py test spain
The start uses no map: the agent's points, and random cells from the 10% that changed most as look-alikes.
The map judges the loop (half A only) and grades the results (half B only)."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from rasterio.warp import transform

src = open(__file__.replace("agent_case", "loop")).read().split("\nout = {}")[0]
exec(src)
import prep  # noqa: E402
import shapely  # noqa: E402

found = json.load(open("data/agent_solar.json"))
geo, year = second_case.polygons()
new = geo[(year >= 2019) & (year <= 2023)]


def cells_of(items):
    x, y = map(np.array, transform("EPSG:4326", prep.CRS, [i["lon"] for i in items], [i["lat"] for i in items]))
    r, c = ((y - prep.Y0) // 320).astype(int), ((x - prep.X0) // 320).astype(int)
    return r * g.inside.shape[1] + c, shapely.points(x, y)


flat, pts = cells_of(found["solar"])
rank = np.argsort(np.argsort(size)) / len(size)
for i, f, p in zip(found["solar"], flat, pts):
    k = at[f]
    j = int(np.argmin(shapely.distance(geo, p)))
    print(f"{i['name'][:34]:34} {i['built'][:9]:9} {i['confidence']:6} cell new {g.new.flat[f]:.2f} "
          f"to new farm {shapely.distance(new, p).min():6.0f} m  nearest any {shapely.distance(geo[j], p):5.0f} m built {year[j]}  "
          f"change rank {rank[k] if k >= 0 else float('nan'):.2f}")
lf, _ = cells_of(found["lookalikes"])
print("look-alikes that the map calls solar:", int(g.pos.flat[lf].sum()), "of", len(lf))
json.dump([int(f) for f in flat], open("data/out/agent_cells.json", "w"))
usable = at[flat][at[flat] >= 0]
pool = np.flatnonzero((size >= np.quantile(size, .9)) & in_a)  # not cleaned with the map
near = [int(f) for f in flat]
PICKS = {}


def run(job):
    n, seed = job
    r = np.random.default_rng(4000 + seed)
    good, bad, res = list(r.choice(usable, n, replace=False)), list(r.choice(pool, 20, replace=False)), []
    for k in range(ROUNDS + 1):
        w = fit(d, good, bad)
        p = g.pick(cells[b], d[b] @ w, near)
        PICKS[n, seed, k] = [int(v) for v in p]
        h = g.pos.flat[p]
        res.append((h[:10].sum(), h[:20].sum(), h.sum()))
        if k < ROUNDS:
            seen = near + [int(cells[v]) for v in good[n:] + bad[20:]]
            for f in at[g.pick(cells[a], d[a] @ w, seen)[:SHOWN]]:
                (good if truth[f] else bad).append(f)
    return res


for n in (5, len(usable)):
    with ThreadPoolExecutor(5) as t:
        r = np.array(list(t.map(run, [(n, s) for s in range(SEEDS)])))
    for k in range(ROUNDS + 1):
        m, lo = np.median(r[:, k], 0), r[:, k].min(0)
        print(f"{n:2} agent examples, judged {k * SHOWN:2}: top10 {m[0]}/{lo[0]} top20 {m[1]}/{lo[1]} top50 {m[2]}/{lo[2]}", flush=True)
json.dump([dict(n=n, seed=s, judged=k * SHOWN, picks=p) for (n, s, k), p in PICKS.items()], open("data/out/agent_case.json", "w"))
