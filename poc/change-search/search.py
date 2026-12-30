"""Change search tests. See PLAN.md. Usage:
  search.py --check | setup CELL | test1 CELL | side CELL | pca CELL | test3 CELL
Each run writes data/out/<name>.json."""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from rasterio.warp import transform
from scipy.ndimage import distance_transform_edt

from prep import CELLS, CRS, NT, TILE, X0, Y0, tile_file

TOP, SEEDS = 50, 20
MERGE = 5000  # metres
LUT = np.arange(-128, 128, dtype="f4")
LUT = (LUT / 127.5) ** 2 * np.sign(LUT)
CANDIDATES = ("change direction", "direction and size", "before and after")
METHODS = ("looks-like",) + CANDIDATES


def label_masks(z, new, late):
    pos = new >= 0.05
    return pos, ~pos & (new >= 0.005) | (late >= 0.005)


def halves():
    """Half A as a set of 25 km blocks, from the 640 m labels."""
    g = Grid.__new__(Grid)
    g.cell = 640
    z = np.load("data/labels_640.npz")
    pos, ign = label_masks(z, z["new"], z["f2025"] + z["f2026"])
    bad = masked(640, 2018) | masked(640, 2024)
    pos &= z["inside"] & ~ign & ~bad
    bi, bj = g.blocks()
    count = {}
    for i, j in zip(bi[pos], bj[pos]):
        count[int(i), int(j)] = count.get((int(i), int(j)), 0) + 1
    ranked = sorted(count, key=lambda b: (-count[b], b))
    return set(ranked[::2]), set(ranked[1::2]), count


def mosaic(cell, year):
    n = TILE // cell
    out = np.full((NT * n, NT * n, 64), -128, "i1")
    for i in range(NT):
        for j in range(NT):
            f = tile_file(year, cell, X0 + i * TILE, Y0 + j * TILE)
            if os.path.exists(f):
                out[j * n:(j + 1) * n, i * n:(i + 1) * n] = np.load(f)
    return out


def masked(cell, year):
    return (mosaic(cell, year) == -128).any(-1)


class Grid:
    """Labels as 2-D maps (rows south to north) and embeddings for the cells inside the region."""

    def __init__(self, cell, end=2024, isolated=False, load=True):
        self.cell = cell
        z = np.load(f"data/labels_{cell}.npz")
        self.inside, self.old, self.loss = z["inside"], z["old"], z["loss"]
        if end == 2024:
            self.new, late = z["new"], z["f2025"] + z["f2026"]
        else:
            self.new, late = z["new"] + z["f2025"], z["f2026"]
        self.pos, ign = label_masks(z, self.new, late)
        bad = np.zeros(self.inside.shape, bool)
        emb = []
        for y in (2018, end):
            m = mosaic(cell, y)
            bad |= (m == -128).any(-1)
            if load:
                emb.append(m[self.inside])
            del m
        self.bad = bad
        ign |= bad
        if isolated:
            ign |= self.pos & (self.old_distance() < 2000)
        self.ign = ign & self.inside
        self.pos &= self.inside & ~ign
        self.neg = self.inside & ~self.ign & ~self.pos
        a, b, _ = halves()
        bi, bj = self.blocks()
        lo_i, lo_j = bi.min(), bj.min()
        table = np.add.outer(np.arange(lo_i, bi.max() + 1), np.arange(lo_j, bj.max() + 1)) % 2 == 0
        for s, v in ((a, True), (b, False)):
            for i, j in s:
                table[i - lo_i, j - lo_j] = v
        self.half_a = table[bi - lo_i, bj - lo_j]
        self.where = np.flatnonzero(self.inside)  # flat grid index of each embedding row
        self.row = np.full(self.inside.size, -1, "i4")
        self.row[self.where] = np.arange(len(self.where))
        self.emb = emb
        r = int(MERGE // cell) + 1
        yy, xx = np.mgrid[-r:r + 1, -r:r + 1] * cell
        self.disc, self.r = xx ** 2 + yy ** 2 <= MERGE ** 2, r

    def blocks(self):
        n = NT * TILE // self.cell
        c = (np.arange(n) + 0.5) * self.cell
        i, j = ((X0 + c) // 25000).astype(int), ((Y0 + c) // 25000).astype(int)
        return np.broadcast_to(i, (n, n)), np.broadcast_to(j[:, None], (n, n))

    def old_distance(self):
        """Distance from the nearest part of each cell to 2018 mining, measured on the 80 m grid."""
        d = distance_transform_edt(np.load("data/labels_80.npz")["old"] == 0) * 80
        k = self.cell // 80
        n = d.shape[0] // k
        return d.reshape(n, k, n, k).min((1, 3))

    def xy(self, flat):
        r, c = np.divmod(flat, self.inside.shape[1])
        return X0 + (c + 0.5) * self.cell, Y0 + (r + 0.5) * self.cell

    def vectors(self, rows, raw=False):
        out = []
        for m in self.emb:
            v = m[rows]
            if raw:
                out.append(v.astype("f4"))
                continue
            v = LUT[v.astype("i2") + 128]
            v /= np.linalg.norm(v, axis=1, keepdims=True)
            out.append(v)
        return out

    def examples(self):
        ok = np.flatnonzero(self.pos & self.half_a & (self.new >= 0.2))
        if len(ok) < 20:
            p = np.flatnonzero(self.pos & self.half_a)
            ok = p[np.argsort(-self.new.flat[p], kind="stable")[:20]]
        return ok

    def pick(self, cand, scores, near=()):
        """Best TOP cells, each more than MERGE from the others and from `near`."""
        s = np.full(self.inside.shape, -np.inf, "f4")
        s.flat[cand] = scores
        p = np.pad(s, self.r, constant_values=-np.inf)
        w, r, k = p.shape[1], self.r, 2 * self.r + 1

        def clear(flat):
            y, x = divmod(int(flat), s.shape[1])
            p[y:y + k, x:x + k][self.disc] = -np.inf
        for f in near:
            clear(f)
        out = []
        while len(out) < TOP:
            y, x = divmod(int(p.argmax()), w)
            if p[y, x] == -np.inf:
                break
            f = (y - r) * s.shape[1] + x - r
            out.append(f)
            clear(f)
        return out


def score(method, e0, e1, q0, q1):
    """Scores for every cell (rows) against every query (columns)."""
    if method == "looks-like":
        return e1 @ q1.T
    if method == "before and after":
        return e0 @ q0.T + e1 @ q1.T
    d, dq = e1 - e0, (q1 - q0).T
    s = d @ dq
    if method == "change direction":
        s /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True) * np.linalg.norm(dq, axis=0), 1e-9)
    return s


def run(g, methods, basis=None, raw=False, **tag):
    """20 draws with 1 and 5 examples. Examples from half A, results from half B."""
    cand = np.flatnonzero(g.inside & ~g.ign & ~g.half_a)
    ex = g.examples()
    draws = [(n, s, ex[np.random.default_rng(s).choice(len(ex), 5, replace=False)[:n]])
             for n in (1, 5) for s in range(SEEDS)]
    q = [np.stack(v) for v in zip(*[[m.mean(0) for m in g.vectors(g.row[d], raw)] for _, _, d in draws])]
    rows = g.row[cand]
    parts = np.array_split(rows, max(1, len(rows) // 500_000))
    if basis is not None:
        q = [v @ basis for v in q]
    res = []
    for m in methods:
        def one(p):
            e = g.vectors(p, raw)
            if basis is not None:
                e = [v @ basis for v in e]
            return score(m, *e, *q)
        with ThreadPoolExecutor(4) as ex_:
            s = np.concatenate(list(ex_.map(one, parts)))
            picks = list(ex_.map(lambda k: g.pick(cand, s[:, k], draws[k][2]), range(len(draws))))
        for (n, seed, d), p in zip(draws, picks):
            res.append(dict(tag, cell=g.cell, method=m, n=n, seed=seed, hits=int(g.pos.flat[p].sum()),
                            old=int((~g.pos.flat[p] & (g.old.flat[p] >= 0.05)).sum()),
                            picks=[int(v) for v in p], examples=[int(v) for v in d]))
    return res


def references(g):
    cand = np.flatnonzero(g.inside & ~g.ign & ~g.half_a)
    top = g.pick(cand, g.new.flat[cand])
    with ThreadPoolExecutor(4) as ex:
        hits = list(ex.map(lambda s: int(g.pos.flat[g.pick(cand, np.random.default_rng(s).random(len(cand)))].sum()),
                           range(100)))
    return dict(cell=g.cell, positive=int(g.pos.sum()), ignore=int(g.ign.sum()), negative=int(g.neg.sum()),
                masked=int((g.bad & g.inside).sum()), pos_a=int((g.pos & g.half_a).sum()),
                pos_b=int((g.pos & ~g.half_a).sum()), examples=len(g.examples()),
                strong=int((g.pos & g.half_a & (g.new >= 0.2)).sum()),
                ceiling=int(g.pos.flat[top].sum()), picked=len(top), chance=float(np.mean(hits)))


def best_method(cell):
    """Best candidate at a cell size: median with 1 example, then median with 5, then worst with 1."""
    rs = json.load(open(f"data/out/test1_{cell}.json"))

    def key(m):
        h = {n: [r["hits"] for r in rs if r["method"] == m and r["n"] == n] for n in (1, 5)}
        return np.median(h[1]), np.median(h[5]), min(h[1])
    return max(CANDIDATES, key=key)


def test1(cell):
    return run(Grid(cell), METHODS)


def side(cell):
    best = best_method(cell)
    out = []
    g = Grid(cell, isolated=True)
    out.append(dict(references(g), variant="isolated"))
    if len(g.examples()) >= 5:  # at 2,560 m half A has too few isolated mines to draw from
        out += run(g, METHODS, variant="isolated")
    g = Grid(cell, end=2025)
    out.append(dict(references(g), variant="end 2025"))
    out += run(g, METHODS, variant="end 2025")
    return out + run(Grid(cell), ("looks-like", best), raw=True, variant="raw")


def pca(cell):
    """Centred fit, applied without subtracting the mean, so 64 numbers give the main run back exactly."""
    g = Grid(cell)
    rows = g.row[np.flatnonzero(g.inside & ~g.bad & g.half_a)]
    rng = np.random.default_rng(0)
    e0, e1 = g.vectors(rng.choice(rows, min(200_000, len(rows)), replace=False))
    out = []
    for fit, x in (("embeddings", np.concatenate([e0, e1])), ("changes", e1 - e0)):
        x = x - x.mean(0)
        v = np.linalg.svd(x, full_matrices=False)[2].T
        for k in (64, 48, 32, 16):
            out += run(g, ("looks-like", best_method(cell)), basis=v[:, :k], fit=fit, k=k)
    return out


def test3(cell):
    g = Grid(cell)
    cand = np.flatnonzero(g.inside & ~g.ign)
    e0, e1 = g.vectors(g.row[cand])
    size = np.linalg.norm(e1 - e0, axis=1)
    p = g.pick(cand, size)
    group = ["new mine" if g.pos.flat[f] else "forest loss" if g.loss.flat[f] >= 0.05 else "other" for f in p]
    return dict(cell=cell, picks=[int(f) for f in p], group=group, old=[float(g.old.flat[f]) for f in p])


def check():
    g = Grid(640)
    x, y = transform("EPSG:4326", CRS, [-69.9561], [-12.7407])
    at = int((y[0] - Y0) // 640), int((x[0] - X0) // 640)
    print("known mine new_frac:", g.new[at])
    assert g.new[at] > 0, "grid is flipped or misaligned"
    cand = np.flatnonzero(g.inside & ~g.ign)
    e0, e1 = g.vectors(g.row[cand])
    for k in np.random.default_rng(0).choice(len(cand), 20, replace=False):
        s = score("looks-like", e0, e1, e0[k:k + 1], e1[k:k + 1])[:, 0]
        assert s[k] >= s.max() - 1e-6, "a query cell must rank itself first"
    n = TILE // 640
    f = [np.load(tile_file(2024, c, X0 + 3 * TILE, Y0 + 3 * TILE)) for c in (80, 640)]
    fine, coarse = (LUT[a.astype("i2") + 128] for a in f)
    mean = fine.reshape(n, 8, n, 8, 64).mean((1, 3))
    cos = (mean * coarse).sum(-1) / np.linalg.norm(mean, axis=-1) / np.linalg.norm(coarse, axis=-1)
    print("80 m averaged vs 640 m overview: share of cells above 0.95 =", (cos > 0.95).mean())
    assert (cos > 0.95).mean() > 0.9
    print("ok")


if __name__ == "__main__":
    if sys.argv[1] == "--check":
        check()
    else:
        name, cell = sys.argv[1], int(sys.argv[2])
        assert cell in CELLS
        os.makedirs("data/out", exist_ok=True)
        fn = {"setup": lambda c: references(Grid(c, load=False)), "test1": test1, "side": side,
              "pca": pca, "test3": test3}[name]
        r = fn(cell)
        json.dump(r, open(f"data/out/{name}_{cell}.json", "w"))
        print(name, cell, r if name == "setup" else "done")
