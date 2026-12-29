"""Search every square for a change like the examples, check the best 20 in pictures, learn, repeat.

Usage: search.py "new solar farms in Chile"
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from rasterio.warp import transform

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import agent  # noqa: E402
from judge import PROJECT, judge, token  # noqa: E402

TABLE = "change.south_america"
ROUNDS, SHOWN, ROWS, NEAR_KM = 4, 20, 5000, 5
COLS = [f"c{i}" for i in range(8)]
MAX_BYTES = 40 * 10 ** 9  # per query, about 23 cents
STEP = json.load(open(HERE + "/data/step.json"))["step"]
COUNTRIES = json.load(open(HERE + "/data/countries.json"))
billed = [0]


def bq(sql, cache=False):
    """Rows of a query as lists of strings."""
    url = f"https://bigquery.googleapis.com/bigquery/v2/projects/{PROJECT}/queries"
    head = {"Content-Type": "application/json", "Authorization": "Bearer " + token("gcp"), "x-goog-user-project": PROJECT}

    def call(u, body=None):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(u, body and json.dumps(body).encode(), head), timeout=90).read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(e.read()[:600].decode()) from e
    r = call(url, dict(query=sql, useLegacySql=False, useQueryCache=cache, maximumBytesBilled=str(MAX_BYTES), timeoutMs=60000, location="US"))
    job = f"{url}/{r['jobReference']['jobId']}?location=US&timeoutMs=60000"
    while not r["jobComplete"]:
        r = call(job)
    billed[0] += int(r.get("totalBytesProcessed", 0))
    rows = r.get("rows", [])
    while r.get("pageToken"):
        r = call(job + "&pageToken=" + r["pageToken"])
        rows += r.get("rows", [])
    return [[c["v"] for c in x["f"]] for x in rows]


def unpack(rows):
    """Eight whole numbers per row back to the 64 changes, in steps."""
    a = np.array([[int(v) for v in r] for r in rows], "<i8").reshape(-1, 8)
    return a.view("u1").reshape(-1, 64).astype("f8") - 128


def spots(ids):
    """Longitude and latitude of the middle of each square."""
    ids = np.array(ids, "i8")
    zone, y, x = ids >> 40, (ids >> 20 & 0xFFFFF) * 320 + 160, (ids & 0xFFFFF) * 320 + 320
    out = np.zeros((len(ids), 2))
    for z in np.unique(zone):  # 100 is added to southern zones, so 32600 + zone gives 327xx for them
        k = zone == z
        out[k] = np.column_stack(transform(f"EPSG:{32600 + z}", "EPSG:4326", x[k], y[k]))
    return out


def km(p, q):
    """Distance from one point to many."""
    q = np.reshape(q, (-1, 2))
    x = np.radians(q[:, 0] - p[0]) * np.cos(np.radians((q[:, 1] + p[1]) / 2))
    return 6371 * np.hypot(x, np.radians(q[:, 1] - p[1]))


def fit(good, bad):
    """Linear rule between two groups, with the spread shrunk halfway to round so few examples are enough."""
    s = (np.cov(good.T, bias=True) + np.cov(bad.T, bias=True)) / 2
    return np.linalg.solve(s + np.eye(len(s)) * np.trace(s) / len(s), good.mean(0) - bad.mean(0))


def where(countries):
    ids = [c["id"] for c in COUNTRIES if c["a2"] in countries]
    return f"where country in ({','.join(map(str, ids))})" if ids else ""


def score(w):
    """SQL for the weighted sum. Whole-number weights are about twice as fast as decimals."""
    return "+".join(f"((c{k // 8} >> {8 * (k % 8)}) & 255) * {round(x * 10000)}" for k, x in enumerate(w / np.abs(w).max()))


def top(w, countries, table=TABLE):
    """The best squares, best first. Grouping them by area in SQL takes three times as long, so apart() spaces them out here.
    ponytail: if a few huge places fill all ROWS a round gets fewer than 20 to check. Group by block in SQL if that happens."""
    r = bq(f"select id, {','.join(COLS)} from {table} {where(countries)} order by {score(w)} desc limit {ROWS}")
    return [int(x[0]) for x in r], unpack([x[1:] for x in r])


def apart(points, seen, n):
    """Positions of the first n points more than 5 km from each other and from the seen ones."""
    free, out = np.ones(len(points), bool), []
    for p in seen:
        free &= km(p, points) > NEAR_KM
    while free.any() and len(out) < n:
        i = int(free.argmax())
        out.append(i)
        free &= km(points[i], points) > NEAR_KM
        free[i] = False
    return out


def background(countries, n=20, seed=0, table=TABLE):
    """Random squares from the 10% that changed most, as the first wrong examples."""
    r = bq(f"select {','.join(COLS)} from {table}_sample {where(countries)} order by farm_fingerprint(concat(cast(id as string), '{seed}')) limit {n}")
    return unpack(r)


def search(what, countries, good, spots_known, seed=0, log=lambda *_: None):
    """good: changes of the examples in steps. Returns places with a yes, best first, and every check made."""
    t0 = time.time()
    good, bad = [np.asarray(g, "f8") for g in good], list(background(countries, seed=seed))
    seen, checks = [tuple(p) for p in spots_known], []
    with ThreadPoolExecutor(20) as ex:
        for k in range(ROUNDS):
            t = time.time()
            ids, v = top(fit(np.array(good), np.array(bad)), countries)
            p = spots(ids)
            pick = apart(p, seen, SHOWN)
            t1 = time.time()

            def check(i):
                try:
                    return judge(p[i][0], p[i][1], what, agent.BEFORE, agent.AFTER, agent.STRICT, "new_")
                except Exception as e:  # one failed picture must not end the search
                    return dict(answer="error", change=str(e)[:80], cost=0)
            says = list(ex.map(check, pick))
            for i, s in zip(pick, says):
                seen.append(tuple(p[i]))
                checks.append(dict(id=ids[i], lon=p[i][0], lat=p[i][1], round=k, answer=s["answer"], change=s["change"], cost=s["cost"], v=v[i]))
                if s["answer"] in ("yes", "no"):
                    (good if s["answer"] == "yes" else bad).append(v[i])
            n = sum(c["answer"] == "yes" for c in checks)
            log(f"round {k + 1}: search {t1 - t:.1f} s, pictures {time.time() - t1:.1f} s, "
                f"{sum(s['answer'] == 'yes' for s in says)} of {len(says)} yes, {n} found, {time.time() - t0:.0f} s")
            if n >= SHOWN or not pick:
                break
    w = fit(np.array(good), np.array(bad))
    yes = sorted((c for c in checks if c["answer"] == "yes"), key=lambda c: -float(c["v"] @ w))
    return yes[:SHOWN], checks


# The 2 km grid the app uses today: rows and columns, west, north, and degrees per square
LOOKS = json.load(open(HERE + "/data/looks.json")) if os.path.exists(HERE + "/data/looks.json") else None


def looks(lat, lon, countries=(), without=(), climate="any", min_c=None, max_c=None, n=10):
    """Places whose 2025 numbers are most like the ones at this point. Same scoring and spacing as the app's Go code."""
    g = LOOKS
    row, col = int((g["north"] - lat) / g["dlat"]), int((lon - g["west"]) / g["dlon"])
    here = row * g["width"] + col
    r = bq(f"select {','.join(COLS)}, temp, country from change.looks where id = {here}")
    if not r:
        return None  # water
    ref, temp = unpack([r[0][:8]])[0].astype(int), r[0][8]
    dot = "+".join(f"((c{k // 8} >> {8 * (k % 8)}) & 255) * {ref[k]}" for k in range(64))
    near = ",".join(str(here + a * g["width"] + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
    num = {c["a2"]: str(c["id"]) for c in COUNTRIES}
    tests = [f"id not in ({near})", "country > 0", "temp is not null"]  # the app leaves out squares with no country or temperature
    if countries:
        tests.append(f"country in ({','.join(num[c] for c in countries if c in num) or 0})")
    if [c for c in without if c in num]:
        tests.append(f"country not in ({','.join(num[c] for c in without if c in num)})")
    if climate != "any" and temp is not None:
        tests.append(f"temp {'>' if climate == 'warmer' else '<'} {int(temp)}")
    tests += [f"temp >= {float(min_c) * 100}"] * (min_c is not None) + [f"temp <= {float(max_c) * 100}"] * (max_c is not None)
    r = bq(f"select id, {dot} - {128 * int(ref.sum())} as score, temp from change.looks where {' and '.join(tests)} order by score desc, id limit 10000")
    gap, out = max(int(50 / (g["dlon"] * 111)), 2), []
    for i, s, t in r:
        a, b = divmod(int(i), g["width"])
        if all(abs(a - o["row"]) + abs(b - o["col"]) >= gap for o in out):
            out.append(dict(row=a, col=b, lat=g["north"] - (a + .5) * g["dlat"], lon=g["west"] + (b + .5) * g["dlon"],
                            score=int(s), warmer=None if t is None or temp is None else (int(t) - int(temp)) / 100))
            if len(out) == n:
                break
    return out


if __name__ == "__main__":
    t0 = time.time()
    spec = agent.understand(sys.argv[1])
    print(json.dumps({k: spec[k] for k in ("mode", "decision", "message", "what", "title", "countries", "since")}, ensure_ascii=False))
    if spec["decision"] == "search" and spec["mode"] == "changed":
        e = agent.examples(spec, log=lambda m, s=0: print(f"  {s:5.1f}s {m}", flush=True))["good"]
        found, checks = search(spec["what"], spec["countries"], [(p["vector"][1] - p["vector"][0]) / STEP for p in e],
                               [], log=lambda m: print("  " + m, flush=True))
        for c in found:
            print(f"  {c['lat']:.4f}, {c['lon']:.4f}  {c['change']}")
        print(f"{len(found)} places, {time.time() - t0:.0f} s in all, BigQuery {billed[0] / 1e9:.1f} GB = ${billed[0] / 2 ** 40 * 6.25:.3f}, "
              f"pictures ${sum(c['cost'] for c in checks):.3f}")
    elif spec["decision"] == "search" and spec["place"]:
        p = spec["place"]
        print(p, spec["without"], spec["climate"], spec["min_c"], spec["max_c"])
        for c in looks(p["lat"], p["lon"], spec["countries"], spec["without"], spec["climate"], spec["min_c"], spec["max_c"]) or []:
            print(f"  {c['lat']:.4f}, {c['lon']:.4f}  score {c['score']}  {c['warmer']:+.1f} C" if c["warmer"] is not None else c)
        print(f"{time.time() - t0:.0f} s in all, BigQuery {billed[0] / 1e9:.1f} GB = ${billed[0] / 2 ** 40 * 6.25:.3f}")
