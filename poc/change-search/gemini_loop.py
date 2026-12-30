"""The loop with Gemini as the judge. Usage: gemini_loop.py test spain|peru
Fixed before the first run: 5 starts of 5 examples, 4 rounds of 20, "unsure" is left out of both groups.
Spain starts from the web agent's places. Peru starts from the mining map, because no agent has looked for mines.
Gemini judges in half A. The map grades half B. The map-judged loop runs from the same starts for comparison."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from rasterio.warp import transform

exec(open(__file__.replace("gemini_loop", "loop")).read().split("\nout = {}")[0])
import prep  # noqa: E402
from judge import MODEL, judge, spent  # noqa: E402

AREA = second_case.AREA
WHAT = {"spain": "a solar farm", "peru": "a gold mine"}[AREA]
STARTS = 5
if AREA == "spain":
    first = json.load(open("data/out/agent_cells.json"))
    pool, near0 = at[first], [int(f) for f in first]
else:
    pool, near0 = targets, []
rand = np.flatnonzero((size >= np.quantile(size, .9)) & in_a)
calls = ThreadPoolExecutor(32)


def ask(rows):
    lon, lat = transform(prep.CRS, "EPSG:4326", *g.xy(cells[rows]))
    return list(calls.map(lambda p: judge(p[0], p[1], WHAT)["answer"], zip(lon, lat)))


def run(job):
    who, seed = job
    r = np.random.default_rng(4000 + seed)
    good, bad = list(r.choice(pool, START, replace=False)), list(r.choice(rand, 20, replace=False))
    seen, res = near0 + [int(cells[v]) for v in good], []
    for k in range(ROUNDS + 1):
        w = fit(d, good, bad)
        p = [int(v) for v in g.pick(cells[b], d[b] @ w, near0)]
        h = g.pos.flat[p]
        res.append(dict(who=who, seed=seed, judged=k * SHOWN, top10=int(h[:10].sum()), top20=int(h[:20].sum()), top50=int(h.sum()), picks=p))
        if k < ROUNDS:
            t = time.time()
            rows = at[g.pick(cells[a], d[a] @ w, seen)[:SHOWN]]
            seen += [int(cells[v]) for v in rows]
            says = ask(rows) if who == "gemini" else ["yes" if truth[v] else "no" for v in rows]
            good += [v for v, s in zip(rows, says) if s == "yes"]
            bad += [v for v, s in zip(rows, says) if s == "no"]
            res[-1].update(shown=[int(cells[v]) for v in rows], says=says, seconds=time.time() - t)
    return res


with ThreadPoolExecutor(5) as t:
    R = [x for r in t.map(run, [(w, s) for w in ("map", "gemini") for s in range(STARTS)]) for x in r]
json.dump(R, open(f"data/out/gemini_loop{'' if MODEL == 'gemini-3.8-flash' else '_' + MODEL}.json", "w"))
for who in ("map", "gemini"):
    for j in range(0, (ROUNDS + 1) * SHOWN, SHOWN):
        q = [r for r in R if r["who"] == who and r["judged"] == j]
        print(AREA, who, "judged", j, *(f"{k} {np.median([r[k] for r in q])}/{min(r[k] for r in q)}" for k in ("top10", "top20", "top50")))
v = {f: s for r in R if r["who"] == "gemini" for f, s in zip(r.get("shown", []), r.get("says", []))}
for t_, name in ((True, "map says yes"), (False, "map says no")):
    print(name, {s: sum(1 for f, x in v.items() if x == s and bool(g.pos.flat[f]) == t_) for s in ("yes", "no", "unsure")})
print("spent $%.3f" % spent())
