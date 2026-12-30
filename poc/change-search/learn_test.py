"""Does a search over embeddings get better when it learns from its wrong results, and does packing the numbers make it cheaper?

Usage: learn_test.py texts | learn | load | bigquery | index_load | index | clean      WORK=folder for the downloads and the results

Written down before the first result, December 30, 2026:

Data. Satellite: the 10% of squares in Spain that changed most from 2018 to 2025, 64 numbers each. Right means a solar farm built since 2018 on
the Global Renewables Watch map, which ends in mid 2024. Our rule was tuned on South America, not on Spain. Texts: 240,942 Wikipedia summaries in
219 kinds (DBPedia Classes, CC0), as 384 numbers each from all-MiniLM-L6-v2. Right means the same kind. The 5 kinds are drawn at random from those
with 300 texts or more and at least 3 sibling kinds. Nothing was tuned on texts.
Halves. Every row is in half A or B. Examples and feedback come from A. Only B is graded, so nobody is graded on what they were told.
Starts. 5 random examples, 5 times for each kind.
Searches. All use the cosine, exact, with no index.
  A  VECTOR_SEARCH with the average of the 5 examples
  B  packed whole numbers in SQL, same average
  C  VECTOR_SEARCH with learned weights: 3 rounds, each marks the best 20 not seen before in half A as right or wrong
  D  packed whole numbers in SQL, same learned weights
Learned weights: fit() of change/search.py as it is. 4,000 random rows as background, each wrong one counts 20 times, .7 and .3.
Satellite results are at least 5 km apart and from the examples, for every search.

Pass marks.
  1 Learning  C has at least 10 more right in its best 50 than A, on average, for satellite and for texts. Both must pass.
  2 Cost      D shares at least 48 of its best 50 with C, and is billed for at least 5 times fewer bytes.
Reported without a mark: learned from the 5 examples and the background only; the average of all the right ones, which ignores the wrong ones;
seconds; and what a filter on a clustered column is billed for.
Limits. The satellite floats are unpacked from the same whole numbers, so only the texts test what rounding costs. The rounds of feedback run
here with the same sums, and the final searches run in BigQuery.

Results, December 30, 2026. BigQuery cost about $0.57.
  1 Learning  FAIL. Right in the best 50: satellite 31.4 for A and 34.2 for C, texts 45.9 and 49.2. The mark could not be reached on texts, because
              A was already too good. That was a mistake in choosing the mark. The worst start on texts went from 25 to 49, seen afterwards.
              The average of only the right ones does nearly as well: 33.0 and 48.6. So the wrong ones add about 1.
  2 Cost      PASS. Billed 6.0 times less for satellite and 7.6 for texts. C and D share at least 49 of 50. On 39 million rows: 20.77 GB and 4.10 GB.
  Seconds     No gain. 0.8 to 0.9 for VECTOR_SEARCH and 1.0 to 1.2 packed, on 39 million rows.
  Filter      VECTOR_SEARCH does read only the rows of one country when the table is clustered by country: 3.80 of 20.77 GB, exact mode.

Second test, rules written before its first result, December 30, 2026: is BigQuery's own vector index as cheap as packing?
  Data        big: 39 million squares of Argentina, Chile and Spain, 64 numbers. text: 240,942 texts, 384 numbers.
  Indexes     IVF and TREE_AH, both kinds BigQuery has, with the settings it picks itself, for the cosine.
  Searches    The average of 5 examples and the learned weights of every start, best 50. IVF looks at its own default share of the groups,
              and at 1%, 5% and 20% of them.
  Found       How many of the exact 50 the index finds. Good enough is 47.5 of 50 on average, for the averages: ordinary searches by example.
  Cost        Bytes billed for one search, and the bytes that the index adds to what is stored.
  Pass mark   Packing wins if it is billed for at most half of what the cheapest good enough index is, on both tables. If no index setting is good
              enough, packing wins on that table.

Results, December 30, 2026. This test cost about $1.70.
  Pass mark   FAIL. Packing loses on both tables.
              big: IVF as it comes finds 49.6 of 50 and is billed 0.48 GB. Packed: 4.10 GB. The whole table: 20.45 GB.
              text: IVF needs 5% of the groups to find 49.8, for 37 MB. Packed: 96 MB. The whole table: 742 MB.
  Defaults    IVF as it comes finds only 26.2 of 50 on the texts, and 3 in the worst search. BigQuery gives no warning.
  TREE_AH     BigQuery did not use it for a single search ("estimated performance gain too low") and billed the whole table.
  Learned     Learned weights are not like any row, and the index finds them badly on big: 34.0 of 50 as it comes, 49.0 at 20% of the groups,
              for 11.05 GB. There packing is 2.7 times cheaper. Seen afterwards, so it is not a pass.
"""
import collections
import csv
import json
import os
import sys
import time

import numpy as np

if sys.argv[1:] != ["texts"]:
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "change"))
    import search as S

W = os.environ.get("WORK", ".") + "/"
KINDS, STARTS, EXAMPLES, ROUNDS, SHOWN, TOP = 5, 5, 5, 3, 20, 50


def texts():
    """Needs onnxruntime and tokenizers<1."""
    import onnxruntime as ort
    from tokenizers import Tokenizer
    t = Tokenizer.from_file(W + "model/tokenizer.json")
    t.enable_truncation(96)
    t.enable_padding()
    o = ort.SessionOptions()
    o.intra_op_num_threads = 8
    m = ort.InferenceSession(W + "model/model.onnx", o, providers=["CPUExecutionProvider"])
    rows = [r["text"] for r in csv.DictReader(open(W + "text/train.csv", encoding="utf-8"))]
    order = np.argsort([len(r) for r in rows], kind="stable")  # alike lengths together, so little is padded
    out, t0 = np.zeros((len(rows), 384), "f4"), time.time()
    for a in range(0, len(rows), 128):
        k = order[a:a + 128]
        e = t.encode_batch([rows[i] for i in k])
        ids, mask = (np.array([getattr(x, n) for x in e], "i8") for n in ("ids", "attention_mask"))
        h = m.run(None, dict(input_ids=ids, attention_mask=mask, token_type_ids=np.zeros_like(ids)))[0]
        v = (h * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
        out[k] = v / np.linalg.norm(v, axis=1, keepdims=True)
        if a // 128 % 200 == 0:
            print(f"{a + len(k):,} of {len(rows):,}, {time.time() - t0:.0f} s", flush=True)
    np.save(W + "texts.npy", out)


def fit(good, bad, base):
    """The same as fit() in change/search.py, for any number of columns."""
    rest = np.concatenate([base] + [np.reshape(bad, (-1, base.shape[1]))] * 20)
    s = np.cov(rest.T, bias=True)
    return np.linalg.solve(.7 * s + .3 * np.eye(len(s)) * np.trace(s) / len(s), np.mean(good, 0) - rest.mean(0))


def best(v, w, use, n, spots=None, near=()):
    """Positions of the best n by cosine, among use. With spots: 5 km apart and from near."""
    q = np.where(use, v @ w.astype("f4"), -np.inf)
    if spots is None:
        k = np.argpartition(-q, n)[:n]
        return k[np.argsort(-q[k], kind="stable")]
    k = np.argsort(-q, kind="stable")[:20000]
    k = k[np.isfinite(q[k])]
    return k[S.apart(spots[k], [spots[i] for i in near], n)]


def rounds(v, right, half, start, rng, spots=None):
    """The four sets of weights that one start ends up with."""
    base = v[rng.choice(len(v), 4000, replace=False)]
    good, bad, seen = list(start), [], list(start)
    out, log = dict(average=v[good].mean(0), background=fit(v[good], v[bad], base)), []
    w = out["background"]
    for _ in range(ROUNDS):
        use = half == 0
        use[seen] = False
        k = best(v, w, use, SHOWN, spots, seen).tolist()
        good += [i for i in k if right[i]]
        bad += [i for i in k if not right[i]]
        seen += k
        log.append(int(right[k].sum()))
        w = fit(v[good], v[bad], base)
    return dict(out, right_only=v[good].mean(0), learned=w), log, seen


def satellite():
    """The most changed squares of Spain, which ones are new solar farms, and in which half they are."""
    import sqlite3
    import shapely
    from rasterio.warp import transform
    f = W + "spain.npz"
    if not os.path.exists(f):
        rows = S.bq(f"select id, size, {','.join(S.COLS)} from change.world_small where country = 62")
        c = sqlite3.connect("file:poc/change-search/data/spain/data/solar.gpkg?mode=ro", uri=True)
        farms = c.execute("select geom, construction_year from solar_all_2024q2 where COUNTRY = 'Spain'").fetchall()
        skip = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}  # GeoPackage header: envelope size by code
        geo = shapely.from_wkb([g[8 + skip[g[3] >> 1 & 7]:] for g, _ in farms])
        at = shapely.get_coordinates(shapely.centroid(geo))
        lon, lat = map(np.array, transform("EPSG:3857", "EPSG:4326", at[:, 0], at[:, 1]))
        big = shapely.area(geo) * np.cos(np.radians(lat)) ** 2  # the map projection makes things look bigger away from the equator
        np.savez(f, id=np.array([int(r[0]) for r in rows]), v=S.unpack([r[2:] for r in rows]).astype("f4"),
                 farms=np.column_stack([lon, lat, np.sqrt(big / np.pi) / 1000, [y for _, y in farms]]))
    z = np.load(f)
    ids, v, farms = z["id"], z["v"], z["farms"]
    if os.path.exists(W + "graded.npz"):
        g = np.load(W + "graded.npz")
        return ids, v / np.linalg.norm(v, axis=1, keepdims=True), g["right"], g["half"], g["spots"], g["middle"]
    spots, new = S.spots(ids), farms[farms[:, 3] >= 2018]
    right, middle = np.zeros(len(ids), bool), []
    for x, y, r, _ in new:
        d = S.km((x, y), spots)
        right |= d < r + .7
        if np.pi * r * r > .1 and d.min() < .25:
            middle.append(int(d.argmin()))
    cell = (np.floor(spots[:, 0] * 2) * 7919 + np.floor(spots[:, 1] * 2)).astype("i8")  # half a degree, so neighbours stay together
    half = np.random.default_rng(1).integers(0, 2, 10 ** 6)[cell % 10 ** 6]
    np.savez(W + "graded.npz", right=right, half=half, spots=spots, middle=np.unique(middle))
    return ids, v / np.linalg.norm(v, axis=1, keepdims=True), right, half, spots, np.unique(middle)


def learn():
    """Learns the weights of every start here, and grades them. The BigQuery part repeats the searches."""
    out = []
    ids, v, right, half, spots, middle = satellite()
    a = middle[half[middle] == 0]
    print(f"satellite: {len(ids):,} squares, {right.sum():,} right, {len(a)} farms to start from. At most", len(best(right[:, None].astype("f4"), np.ones(1), (half == 1) & right, TOP * 4, spots)), "right places 5 km apart in half B")
    for s in range(STARTS):
        rng = np.random.default_rng([2, s])
        out.append(("satellite", "solar farm", s, *rounds(v, right, half, rng.choice(a, EXAMPLES, replace=False), rng, spots), v, right, half, spots))
    v = np.load(W + "texts.npy")
    rows = [(r["l2"], r["l3"]) for r in csv.DictReader(open(W + "text/train.csv", encoding="utf-8"))]
    count = collections.Counter(rows)
    sisters = collections.Counter(a for a, _ in count)
    able = sorted(k for k, n in count.items() if n >= 300 and sisters[k[0]] >= 4)
    half = np.random.default_rng(1).integers(0, 2, len(v))
    for k in np.random.default_rng(3).choice(len(able), KINDS, replace=False):
        right = np.array([r == able[k] for r in rows])
        for s in range(STARTS):
            rng = np.random.default_rng([4, int(k), s])
            out.append(("texts", able[k][1], s, *rounds(v, right, half, rng.choice(np.flatnonzero(right & (half == 0)), EXAMPLES, replace=False), rng), v, right, half, None))
    keep = []
    for data, kind, s, ws, log, seen, v, right, half, spots in out:
        hits = {n: int(right[best(v, w, half == 1, TOP, spots)].sum()) for n, w in ws.items()}
        print(f"{data:9} {kind:22} start {s}  feedback right {log}  best {TOP}: {hits}", flush=True)
        keep.append(dict(data=data, kind=kind, start=s, log=log, here=hits, weights={n: w.tolist() for n, w in ws.items()}))
    json.dump(keep, open(W + "learned.json", "w"))
    for data in ("satellite", "texts"):
        print(data, {n: round(float(np.mean([k["here"][n] for k in keep if k["data"] == data])), 1) for n in keep[0]["here"]})


def pack(v, step):
    """Whole numbers from -127 to 127 plus 128, 8 to a column."""
    u = (np.clip(np.rint(v / step), -127, 127) + 128).astype("u1")
    return u.reshape(len(v), -1, 8).copy().view("<i8")[..., 0]


def load():
    """Four small tables from here, and one bigger one made in BigQuery from the change table: Argentina, Chile and Spain as plain floats."""
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    import pyarrow as pa
    import pyarrow.parquet as pq
    z, (_, _, _, sat_half, _, _) = np.load(W + "spain.npz"), satellite()
    t = np.load(W + "texts.npy")
    step = float(np.quantile(np.abs(t[::50]), .9999) / 127)
    parts = {"sat": (z["v"], sat_half, 1.0), "text": (t, np.random.default_rng(1).integers(0, 2, len(t)), step)}
    for name, (v, half, step) in parts.items():
        base = dict(id=np.arange(len(v)), half=half.astype("i8"))
        flat = pa.array(v.reshape(-1).astype("f4"))
        pq.write_table(pa.table(dict(base, emb=pa.ListArray.from_arrays(pa.array(np.arange(0, v.size + 1, v.shape[1], dtype="i4")), flat))), f"{W}{name}_float.parquet", compression="zstd")
        c = pack(v, step)
        size = np.linalg.norm((np.clip(np.rint(v / step), -127, 127)), axis=1).astype("f8")
        pq.write_table(pa.table(dict(base, size=size, **{f"c{i}": c[:, i] for i in range(c.shape[1])})), f"{W}{name}_packed.parquet", compression="zstd")
    subprocess.run(["bq", "--project_id=tierra-ai", "--location=US", "mk", "-f", "--dataset", "tierra-ai:bench"], check=True, stdout=subprocess.DEVNULL)

    def send(n):
        r = subprocess.run(["bq", "--project_id=tierra-ai", "--location=US", "load", "--replace", "--source_format=PARQUET", "--parquet_enable_list_inference", f"bench.{n}", f"{W}{n}.parquet"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return n, r.returncode, (r.stdout + r.stderr)[-200:] if r.returncode else ""
    one = ",".join(f"cast(((c{k // 8} >> {8 * (k % 8)}) & 255) - 128 as float64)" for k in range(64))
    with ThreadPoolExecutor(5) as ex:
        jobs = [ex.submit(send, n) for n in ("sat_float", "sat_packed", "text_float", "text_packed")]
        big = ex.submit(ask, f"create or replace table bench.big_float cluster by country as select id, country, [{one}] as emb from change.world where country in (3, 6, 62)")
        print([j.result() for j in jobs], big.result()[1:], flush=True)


spent, last = [0], [{}]


def ask(sql):
    """Rows, bytes billed and seconds of one query. Stops at $1.15 a run, and one query can add 24 cents to that."""
    assert spent[0] < 1.15 / 6.25 * 2 ** 40, "enough"
    url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{S.PROJECT}/"
    head = {"Content-Type": "application/json", "Authorization": "Bearer " + S.token("gcp"), "x-goog-user-project": S.PROJECT}

    def call(path, body=None):
        try:
            return json.loads(S.urllib.request.urlopen(S.urllib.request.Request(url + path, body and json.dumps(body).encode(), head), timeout=100).read())
        except S.urllib.error.HTTPError as e:
            raise RuntimeError(e.read()[:500].decode()) from e
    j = call("jobs", dict(configuration=dict(query=dict(query=sql, useLegacySql=False, useQueryCache=False, maximumBytesBilled=str(42 * 10 ** 9))), jobReference=dict(projectId=S.PROJECT, location="US")))
    name, rows, page = j["jobReference"]["jobId"], [], ""
    while True:
        r = call(f"queries/{name}?location=US&timeoutMs=60000&maxResults=20000{page}")
        if not r["jobComplete"]:
            continue
        rows += [[c["v"] for c in x["f"]] for x in r.get("rows", [])]
        if "pageToken" not in r:
            break
        page = "&pageToken=" + r["pageToken"]
    s = call(f"jobs/{name}?location=US")["statistics"]
    b = int(s["query"].get("totalBytesBilled", 0))
    spent[0] += b
    last[0] = s["query"]
    return rows, b, (int(s["endTime"]) - int(s["startTime"])) / 1000


def with_function(table, ws, k):
    """VECTOR_SEARCH, exact. ws: several sets of weights in one go."""
    q = " union all ".join(f"select {i} as q, [{','.join(f'{x:.7g}' for x in w)}] as emb" for i, w in enumerate(ws))
    return f"""select query.q, base.id from vector_search({table}, 'emb', ({q}), 'emb', top_k => {k}, distance_type => 'COSINE', options => '{{"use_brute_force":true}}') order by 1, distance"""


def packed(table, w, k, where):
    w = np.round(np.array(w) / np.abs(w).max() * 10000).astype(int)
    total = "+".join(f"((c{i // 8} >> {8 * (i % 8)}) & 255) * {x}" for i, x in enumerate(w))
    return f"select id from {table} where {where} order by ({total} - {128 * int(w.sum())}) / nullif(size, 0) desc limit {k}"


def bigquery():
    from concurrent.futures import ThreadPoolExecutor
    runs = json.load(open(W + "learned.json"))
    ids, _, sat_right, _, spots, middle = satellite()
    kinds = np.array([r["l3"] for r in csv.DictReader(open(W + "text/train.csv", encoding="utf-8"))])
    result = {}
    for data, t in (("satellite", "sat"), ("texts", "text")):
        mine = [r for r in runs if r["data"] == data]
        k = 5000 if t == "sat" else TOP
        ways = [(r, n) for r in mine for n in ("average", "learned")]
        rows, b, sec = ask(with_function(f"(select id, emb from bench.{t}_float where half = 1)", [r["weights"][n] for r, n in ways], k))
        found = collections.defaultdict(list)
        for q, i in rows:
            found[int(q)].append(int(i))
        with ThreadPoolExecutor(6) as ex:
            other = list(ex.map(lambda x: [int(i[0]) for i in ask(packed(f"bench.{t}_packed", x[0]["weights"][x[1]], k, "half = 1"))[0]], ways))

        def shown(k):
            k = np.array(k)
            return k[S.apart(spots[k], [], TOP)] if t == "sat" else k[:TOP]
        got = collections.defaultdict(list)
        for j, (r, n) in enumerate(ways):
            f, p = shown(found[j]), shown(other[j])
            right = sat_right if t == "sat" else kinds == r["kind"]
            got[n].append((r["kind"], r["start"], int(right[f].sum()), int(right[p].sum()), len(set(f.tolist()) & set(p.tolist())), r["here"][n]))
        for a, c in zip(got["average"], got["learned"]):
            print(f"{data:9} {a[0]:20} start {a[1]}   A {a[2]:2}  B {a[3]:2}   C {c[2]:2}  D {c[3]:2}   C and D share {c[4]}   here {a[5]} {c[5]}", flush=True)
        A, B, C, D = (np.mean([x[i] for x in got[n]]) for n, i in (("average", 2), ("average", 3), ("learned", 2), ("learned", 3)))
        share = [x[4] for x in got["learned"]]
        w = mine[0]["weights"]["learned"]
        one, two = ask(with_function(f"(select id, emb from bench.{t}_float where half = 1)", [w], TOP)), ask(packed(f"bench.{t}_packed", w, TOP, "half = 1"))
        print(f"== {data}: A {A:.1f}  B {B:.1f}  C {C:.1f}  D {D:.1f}. Learning adds {C - A:+.1f}. C and D share {np.mean(share):.1f}, at least {min(share)}. Billed {one[1] / 1e6:.0f} MB against {two[1] / 1e6:.0f} MB, {one[1] / two[1]:.1f} times less", flush=True)
        result[data] = dict(A=A, B=B, C=C, D=D, share=share, bytes=(one[1], two[1]))
    w = next(r for r in runs if r["data"] == "satellite")["weights"]["learned"]
    for name, c in (("Argentina, Chile and Spain, 39 million rows", "country in (3, 6, 62)"), ("only Chile, 7 million rows", "country = 3")):
        f = [ask(with_function(f"(select id, emb from bench.big_float where {c})", [w], TOP)) for _ in range(3)]
        p = [ask(packed("change.world", w, TOP, c)) for _ in range(3)]
        print(f"== {name}: VECTOR_SEARCH {f[0][1] / 1e9:.2f} GB, {[x[2] for x in f]} s.  Packed {p[0][1] / 1e9:.2f} GB, {[x[2] for x in p]} s. Share {len({r[0] for r in map(tuple, [x[1:] for x in f[0][0]])} & {r[0] for r in p[0][0]})} of {TOP}", flush=True)
        result[name] = dict(function=[x[1:] for x in f], packed=[x[1:] for x in p])
    json.dump(result, open(W + "result.json", "w"))
    print(f"BigQuery ${spent[0] / 2 ** 40 * 6.25:.2f}")


def index_load():
    """Copies of the tables with an index each. BigQuery builds an index in the background, for free."""
    import subprocess
    subprocess.run(["bq", "--project_id=tierra-ai", "--location=US", "mk", "-f", "--dataset", "tierra-ai:bench"], check=True, stdout=subprocess.DEVNULL)
    for n in ("text_float", "text_packed"):
        subprocess.run(["bq", "--project_id=tierra-ai", "--location=US", "load", "--replace", "--source_format=PARQUET", "--parquet_enable_list_inference", f"bench.{n}", f"{W}{n}.parquet"],
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    one = ",".join(f"cast(((c{k // 8} >> {8 * (k % 8)}) & 255) - 128 as float64)" for k in range(64))
    ask(f"create or replace table bench.big_float as select id, [{one}] as emb from change.world where country in (3, 6, 62)")
    for t in ("big", "text"):
        for kind in ("ivf", "tree_ah"):
            ask(f"create or replace table bench.{t}_{kind} copy bench.{t}_float")
            ask(f"create or replace vector index i_{t}_{kind} on bench.{t}_{kind}(emb) options(index_type='{kind.upper()}', distance_type='COSINE')")
            print(t, kind, "asked for", flush=True)
    print(f"BigQuery ${spent[0] / 2 ** 40 * 6.25:.2f}")


def built():
    return ask("select table_name, coverage_percentage, total_logical_bytes from bench.INFORMATION_SCHEMA.VECTOR_INDEXES order by 1")[0]


def index():
    runs, state = json.load(open(W + "learned.json")), built()
    print(state, flush=True)
    assert len(state) == 4 and all(int(r[1]) == 100 for r in state), "not built yet"
    result = {}
    for t, data, n in (("text", "texts", 240942), ("big", "satellite", 39331990)):  # the cheap one first
        mine = [r for r in runs if r["data"] == data]
        ws = [r["weights"][k] for k in ("average", "learned") for r in mine]

        def look(table, options, few=None):
            sql = with_function(f"table bench.{table}", few or ws, TOP).replace('{"use_brute_force":true}', options)
            rows, b, sec = ask(sql)
            got = collections.defaultdict(set)
            for q, i in rows:
                got[int(q)].add(i)
            return got, b, sec
        exact, b, _ = look(f"{t}_float", '{"use_brute_force":true}')
        assert b >= n * 8
        tries = [("exact", f"{t}_float", '{"use_brute_force":true}'), ("IVF default", f"{t}_ivf", "{}")]
        tries += [(f"IVF {f:.0%}", f"{t}_ivf", f'{{"fraction_lists_to_search":{f}}}') for f in (.01, .05, .2)] + [("TREE_AH", f"{t}_tree_ah", "{}")]
        for name, table, options in tries:
            got = exact if name == "exact" else look(table, options)[0]
            hit = [len(got[i] & exact[i]) for i in range(len(ws))]
            _, b, sec = look(table, options, [ws[0]])
            used = last[0].get("vectorSearchStatistics", {})
            result[t, name] = (float(np.mean(hit[:len(mine)])), float(np.mean(hit[len(mine):])), b, sec)
            print(f"{t:5} {name:12} finds {np.mean(hit[:len(mine)]):.1f} of {TOP} for averages (least {min(hit[:len(mine)])}), {np.mean(hit[len(mine):]):.1f} for learned   billed {b / 1e6:,.0f} MB  {sec:.1f} s  {used.get('indexUsageMode', '')} {[r.get('code') for r in used.get('indexUnusedReasons', [])]}", flush=True)
        _, b, sec = ask(packed("change.world", ws[0], TOP, "country in (3, 6, 62)") if t == "big" else packed("bench.text_packed", ws[0], TOP, "true"))
        good = [v[2] for (a, k), v in result.items() if a == t and k != "exact" and v[0] >= 47.5]
        print(f"== {t}: packed {b / 1e6:,.0f} MB, {sec:.1f} s. Cheapest good enough index {min(good) / 1e6:,.0f} MB, {min(good) / b:.1f} times packed" if good else f"== {t}: packed {b / 1e6:,.0f} MB. No index setting is good enough", flush=True)
    print(f"BigQuery ${spent[0] / 2 ** 40 * 6.25:.2f}")


def clean():
    """Removes only the tables made by load()."""
    import subprocess
    for n in ("sat_float", "sat_packed", "text_float", "text_packed", "big_float", "big_ivf", "big_tree_ah", "text_ivf", "text_tree_ah"):
        subprocess.run(["bq", "--project_id=tierra-ai", "rm", "-f", "-t", f"bench.{n}"], check=True, stdin=subprocess.DEVNULL)
    subprocess.run(["bq", "--project_id=tierra-ai", "rm", "-f", "-d", "bench"], check=True, stdin=subprocess.DEVNULL)


if __name__ == "__main__":
    globals()[sys.argv[1]]()
