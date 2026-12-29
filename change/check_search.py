"""Does BigQuery give the same answers as the same sum done here? Usage: check_search.py AREA. Also times a whole-area search."""
import glob
import sys
import time

import numpy as np
import pyarrow.parquet as pq

import search as S

area = sys.argv[1]
files = sorted(glob.glob(f"{S.HERE}/data/{area}/*.parquet"))
rows = sum(pq.ParquetFile(f).metadata.num_rows for f in files)
n, ids, total = S.bq(f"select count(*), count(distinct id), sum(size) from change.{area}")[0]
print(f"rows here {rows:,}, in BigQuery {int(n):,}, different ids {int(ids):,}")
assert rows == int(n) == int(ids)

rng = np.random.default_rng(5)
one = pq.read_table(f"{S.HERE}/data/{area}/19S_004.parquet")  # part of Peru, Bolivia and Brazil
a = S.unpack(list(zip(*[one[c].to_pylist() for c in S.COLS]))[:200000])
ids = one["id"].to_numpy()[:200000]
w = S.fit(a[rng.choice(len(a), 5)], a[rng.choice(len(a), 20)], a[rng.choice(len(a), 4000)])
here = ids[np.argsort(-S.rate(a, np.round(w / np.abs(w).max() * 10000)), kind="stable")[:50]]
part = ",".join(map(str, ids[rng.choice(len(ids), 20000, replace=False)].tolist() + here.tolist()))
there = [int(r[0]) for r in S.bq(f"select id from change.{area} where id in ({part}) order by {S.score(w)} desc limit 50")]
print("same places in the top 50:", len(set(there) & set(here.tolist())))
for name, c in (("whole area", []), ("Chile", ["CL"])):
    s = []
    for _ in range(3):
        b, t = S.billed[0], time.time()
        S.top(w, c, f"change.{area}")
        s.append(round(time.time() - t, 1))
    print(f"{name}: {s} s, {(S.billed[0] - b) / 1e9:.1f} GB = ${(S.billed[0] - b) / 2 ** 40 * 6.25:.3f}")
