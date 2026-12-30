"""Search, judge the top 20, learn from right and wrong, repeat. Usage: loop.py test spain|peru
Added after second_case.py failed for solar, so this is exploratory. The map plays the judge, which is a best case.
Judging happens in half A only. Half B is only graded."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import second_case  # noqa: F401  sets the area from argv
from search import SEEDS, Grid

START, ROUNDS, SHOWN = 5, 4, 20
g = Grid(320)
cells = np.flatnonzero(g.inside & ~g.ign)
e0, e1 = g.vectors(g.row[cells])
d = e1 - e0
size = np.linalg.norm(d, axis=1)
truth, in_a = g.pos.flat[cells], g.half_a.flat[cells]
at = np.full(g.inside.size, -1)
at[cells] = np.arange(len(cells))
targets = at[g.examples()]
others = np.flatnonzero((size >= np.quantile(size, .9)) & in_a & ~truth & (g.new.flat[cells] == 0) & (g.old.flat[cells] == 0))
a, b = np.flatnonzero(in_a), np.flatnonzero(~in_a)


def fit(x, good, bad):
    """Linear rule between two groups, with the spread shrunk halfway to round so few examples are enough."""
    p, n = x[good], x[bad]
    s = (np.cov(p.T, bias=True) + np.cov(n.T, bias=True)) / 2
    return np.linalg.solve(s + np.eye(len(s)) * np.trace(s) / len(s), p.mean(0) - n.mean(0))


def draw(job):
    name, x, seed = job
    r = np.random.default_rng(3000 + seed)
    good, bad = list(r.choice(targets, START, replace=False)), list(r.choice(others, 20, replace=False))
    res = []
    for k in range(ROUNDS + 1):
        w = fit(x, good, bad)
        p = g.pick(cells[b], x[b] @ w)
        h = g.pos.flat[p]
        res.append((int(h[:10].sum()), int(h[:20].sum()), int(h.sum()), len(good), len(bad)))
        if k < ROUNDS:
            near = cells[np.array(good[START:] + bad[20:], int)]
            for f in at[g.pick(cells[a], x[a] @ w, near)[:SHOWN]]:
                (good if truth[f] else bad).append(f)
    return res


out = {}
for name, x in (("change", d), ("before and after", np.concatenate([e0, e1], 1))):
    with ThreadPoolExecutor(4) as t:
        r = np.array(list(t.map(draw, [(name, x, s) for s in range(SEEDS)])))
    out[name] = r.tolist()
    for k in range(ROUNDS + 1):
        m, lo = np.median(r[:, k], 0), r[:, k].min(0)
        print(f"{second_case.AREA} {name:17} judged {k * SHOWN:3}  top10 {m[0]}/{lo[0]} top20 {m[1]}/{lo[1]} top50 {m[2]}/{lo[2]}  right {m[3]} wrong {m[4]}", flush=True)
json.dump(out, open("data/out/loop_320.json", "w"))
