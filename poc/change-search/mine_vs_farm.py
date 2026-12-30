"""Can the search tell new mines from farm clearings? Usage: mine_vs_farm.py CELL. Writes data/out/mine_vs_farm_CELL.json.
Learn from half A, grade on half B. "Farm" = forest loss with no mining on the map, so it is mostly but not only farms.
Pass, fixed before the first run: with 20 examples of each, at least 80% of mines and 80% of farms named correctly."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from search import SEEDS, Grid

cell = int(sys.argv[1])
g = Grid(cell)
farm = g.neg & (g.loss >= 0.2) & (g.new == 0) & (g.old == 0)
mines_a, farms_a = g.examples(), np.flatnonzero(farm & g.half_a)
cand = np.flatnonzero(g.inside & ~g.ign & ~g.half_a)
mine_b = (g.pos & (g.new >= 0.2)).flat[cand]
farm_b = farm.flat[cand]
far_b = mine_b & (g.old_distance().flat[cand] >= 2000)
print(cell, "examples: mines", len(mines_a), "farms", len(farms_a),
      "| graded: mines", mine_b.sum(), "far from old mines", far_b.sum(), "farms", farm_b.sum(), flush=True)
parts = np.array_split(g.row[cand], max(1, len(cand) // 200_000))
diff = lambda rows: np.subtract(*g.vectors(rows)[::-1])
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def everywhere(f):
    with ThreadPoolExecutor(4) as t:
        return np.concatenate(list(t.map(f, parts)))


def summary(picks):
    hit = [g.pos.flat[p] for p in picks]
    return {f"top{k}": [int(h[:k].sum()) for h in hit] for k in (10, 20, 50)} | {
        f"farms_top{k}": [int(farm.flat[p[:k]].sum()) for p in picks] for k in (20, 50)}


out = []
size = everywhere(lambda p: np.linalg.norm(diff(p), axis=1))
big = g.pick(cand, size)
for n in (5, 20, 200):
    rng = [np.random.default_rng(2000 + s) for s in range(SEEDS)]
    dm = [r.choice(mines_a, n, replace=False) for r in rng]
    df = [r.choice(farms_a, n, replace=False) for r in rng]
    m, f = (np.stack([diff(g.row[d]).mean(0) for d in ds]) for ds in (dm, df))
    s_m = everywhere(lambda p: diff(p) @ m.T)
    s_f = everywhere(lambda p: diff(p) @ f.T)
    # closest type by angle: positive means closer to the mine fingerprint
    lean = s_m / np.linalg.norm(m, axis=1) - s_f / np.linalg.norm(f, axis=1)
    scores = {"mines only": s_m, "mines minus farms": s_m - s_f,
              "mines only, farm-like dropped": np.where(lean > 0, s_m, -np.inf)}
    with ThreadPoolExecutor(4) as t:
        for name, s in scores.items():
            r = summary(list(t.map(lambda k: g.pick(cand, s[:, k], ()), range(SEEDS))))
            out.append(dict(n=n, method=name, **r))
            print(n, f"{name:30}", {k: (float(np.median(v)), min(v)) for k, v in r.items()}, flush=True)
    said = lean > 0
    at = np.searchsorted(cand, big)
    lab = dict(n=n, method="label", mines=said[mine_b].mean(0).tolist(), far=said[far_b].mean(0).tolist(),
               farms=(~said[farm_b]).mean(0).tolist(),
               big_mine=[int(g.pos.flat[big].sum())] * SEEDS, big_said=said[at].sum(0).tolist(),
               big_right=(said[at] & g.pos.flat[big][:, None]).sum(0).tolist())
    lab["right_when_said_mine"] = (said[mine_b].sum(0) / (said[mine_b].sum(0) + said[farm_b].sum(0))).tolist()
    out.append(lab)
    print(n, "label", {k: (round(float(np.median(v)), 3), round(min(v), 3)) for k, v in lab.items() if isinstance(v, list)}, flush=True)
json.dump(out, open(f"data/out/mine_vs_farm_{cell}.json", "w"))
