"""Search every square for a change like the examples, check the best 20 in pictures, learn, repeat.

Usage: search.py "new solar farms in Chile"
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from rasterio.warp import transform

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
import agent  # noqa: E402
from judge import PROJECT, token  # noqa: E402

TABLE = "change.south_america"
ROUNDS, SHOWN, ROWS, NEAR_KM = 4, 20, 5000, 5
PATIENCE = 45  # seconds to wait for the picture checks of a round. Most take under 30
SOFT = 20  # added to the size of a change, in steps, so tiny changes do not win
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


def fit(good, bad, base):
    """Linear rule between the examples and everything else that changed. A rejected place counts as 20 random ones.
    Chosen on the solar farm map of South America: with only 20 random squares the search found almost none."""
    rest = np.concatenate([base] + [np.reshape(bad, (-1, 64))] * 20)
    s = np.cov(rest.T, bias=True)
    return np.linalg.solve(.7 * s + .3 * np.eye(len(s)) * np.trace(s) / len(s), np.mean(good, 0) - rest.mean(0))


def rate(v, w):
    """Weighted sum over the size of the change, so the kind of change counts and not only how big it is."""
    return v @ w / (np.linalg.norm(v, axis=-1) + SOFT)


def where(countries, box=()):
    """box: west, south, east, north. Only roughly here, up to a zone too wide and half a degree too high. inside() does the rest."""
    ids = [c["id"] for c in COUNTRIES if c["a2"] in countries]
    parts = [f"country in ({','.join(map(str, ids))})"] if ids else []
    if box:
        a, b = (min(int((x + 180) // 6) + 1, 60) for x in (box[0], box[2]))
        s, n = (int(y * 110600 / 320) for y in (box[1] - .5, box[3] + .5))
        half = [f"id >> 40 between {a + k} and {b + k} and ((id >> 20) & 1048575) between {max(s + up, 0)} and {n + up}" for k, up in ((0, 0), (100, 31250))]
        parts.append(f"({' or '.join(half)})")
    return "where " + " and ".join(parts) if parts else ""


def inside(p, box):
    return (p[:, 0] >= box[0]) & (p[:, 0] <= box[2]) & (p[:, 1] >= box[1]) & (p[:, 1] <= box[3]) if box else np.ones(len(p), bool)


def score(w):
    """rate() in SQL. Whole-number weights are about twice as fast as decimals. The size column is in thousandths."""
    w = np.round(w / np.abs(w).max() * 10000).astype(int)
    total = "+".join(f"((c{k // 8} >> {8 * (k % 8)}) & 255) * {x}" for k, x in enumerate(w))
    return f"({total} - {128 * w.sum()}) / (size + {SOFT * STEP * 1000:.3f})"


def top(w, countries, table=TABLE, each=None, box=()):
    """The best squares, best first. Grouping them by area in SQL takes three times as long, so apart() spaces them out here.
    ponytail: if a few huge places fill all ROWS a round gets fewer than 20 to check. Group by block in SQL if that happens.
    each: only the best few hundred squares of every country, or one country could fill all the rows."""
    few = f"qualify row_number() over (partition by country order by {score(w)} desc) <= {ROWS // 20}" if each else ""
    r = bq(f"select id, country, {','.join(COLS)} from {table} {where(countries, box) or 'where true'} {few} order by {score(w)} desc limit {ROWS}")
    return [int(x[0]) for x in r], unpack([x[2:] for x in r]), np.array([int(x[1] or 0) for x in r])


def apart(points, seen, n, group=None, each=None, had=()):
    """Positions of the first n points more than 5 km from each other and from the seen ones.
    each: at most this many from one group (a country), counting the ones it already had."""
    free, out, count = np.ones(len(points), bool), [], Counter(had)
    for g in [g for g in count if each and count[g] >= each]:
        free &= group != g
    for p in seen:
        free &= km(p, points) > NEAR_KM
    while free.any() and len(out) < n:
        i = int(free.argmax())
        out.append(i)
        free &= km(points[i], points) > NEAR_KM
        free[i] = False
        if each:
            count[group[i]] += 1
            if count[group[i]] >= each:
                free &= group != group[i]
    return out


def background(countries, n=4000, seed=0, table=TABLE):
    """Random squares from the 10% that changed most, as the first wrong examples."""
    r = bq(f"select {','.join(COLS)} from {table.removesuffix('_small')}_sample {where(countries)} order by farm_fingerprint(concat(cast(id as string), '{seed}')) limit {n}")
    return unpack(r)


def search(what, lookalikes, countries, good, spots_known, seed=0, log=lambda *_: None, table=TABLE, after=lambda *_: None, want=SHOWN, each=None, box=(), since=0, keep=None):
    """good: changes of the examples in steps. Returns places with a yes, best first, and every check made.
    after(places, checks) is called at the end of each round, so a page can show what is there so far.
    It stops once it has found as many as want. Every round checks 20, so there can be more.
    each: at most this many places from one country. box: west, south, east, north limits.
    keep: says which of many points may be shown, for a state inside its box.
    since: also ask of every yes if it was there before that year. Those come last, marked old, and do not count towards want."""
    t0 = time.time()
    good, bad, base = [np.asarray(g, "f8") for g in good], [], background(countries, seed=seed, table=table)
    seen, checks = [tuple(p) for p in spots_known], []
    def look(q):
        r = agent.check(q[0], q[1], what, lookalikes)
        if since and r["answer"] == "yes":
            try:
                r["old"] = agent.older(q[0], q[1], what, since)
            except Exception as e:  # shown, because the change itself is real
                print("date check failed:", repr(e)[:150], flush=True)
        return r
    ex = ThreadPoolExecutor(2 * SHOWN)  # twice as many as a round needs, in case some are still stuck in the one before
    for k in range(ROUNDS):
        t = time.time()
        ids, v, land = top(fit(good, bad, base), countries, table, each, box)
        p = spots(ids)
        ok = inside(p, box)
        if keep:
            ok &= keep(p)
        ids, v, land, p = [i for i, k in zip(ids, ok) if k], v[ok], land[ok], p[ok]
        pick = apart(p, seen, SHOWN, land, each, [c["country"] for c in checks if c["answer"] == "yes" and not c["old"]])
        t1 = time.time()
        says = {i: dict(answer="error", change="too slow", cost=0) for i in pick}
        jobs = {ex.submit(look, p[i]): i for i in pick}
        for job in agent.done_by(jobs, PATIENCE * (1.5 if since else 1)):
            try:
                says[jobs[job]] = job.result()
            except Exception as e:  # one failed picture must not end the search
                says[jobs[job]]["change"] = str(e)[:80]
        for i, s in says.items():
            seen.append(tuple(p[i]))
            checks.append(dict(id=ids[i], country=land[i], lon=p[i][0], lat=p[i][1], round=k, answer=s["answer"], change=s["change"], cost=s["cost"], v=v[i], old=s.get("old", False)))
            if s["answer"] in ("yes", "no"):
                (good if s["answer"] == "yes" else bad).append(v[i])
        n = sum(c["answer"] == "yes" and not c["old"] for c in checks)
        log(f"round {k + 1}: search {t1 - t:.1f} s, pictures {time.time() - t1:.1f} s, "
            f"{sum(s['answer'] == 'yes' for s in says.values())} of {len(says)} yes, {n} found, {time.time() - t0:.0f} s")
        w = fit(good, bad, base)
        yes = sorted((c for c in checks if c["answer"] == "yes"), key=lambda c: -float(rate(c["v"], w)))
        yes = [c for old in (False, True) for c in [c for c in yes if c["old"] == old][:SHOWN]]
        after(yes, checks)
        if n >= want or not pick:
            break
    ex.shutdown(wait=False, cancel_futures=True)
    return yes, checks


# The 2 km grid the app uses today: rows and columns, west, north, and degrees per square
LOOKS_TABLE = os.environ.get("CHANGE_LOOKS", "looks_water")  # see fill_looks.py
LOOKS = json.load(open(HERE + "/data/looks.json")) if os.path.exists(HERE + "/data/looks.json") else None


def looks(lat, lon, countries=(), without=(), climate="any", min_c=None, max_c=None, n=10, leave_out=(), by_min=0, by_max=None, box=()):
    """box: only inside it, and closer together, because it may be small. Places whose 2025 numbers are most like the ones at this point. Same scoring and spacing as the app's Go code."""
    g = LOOKS
    row, col = int((g["north"] - lat) / g["dlat"]), int((lon - g["west"]) / g["dlon"])
    # The open sea has no squares, so a point just off a coast needs the nearest one, up to 6 km away
    around = {(row + a) * g["width"] + col + b: (a * a + b * b, a, b) for a in range(-3, 4) for b in range(-3, 4)}
    r = bq(f"select {','.join(COLS)}, temp, id from change.{LOOKS_TABLE} where id in ({','.join(map(str, around))})")
    if not r:
        return None  # open water
    r = min(r, key=lambda x: around[int(x[9])])
    ref, temp, here = unpack([r[:8]])[0].astype(int), r[8], int(r[9])
    dot = "+".join(f"((c{k // 8} >> {8 * (k % 8)}) & 255) * {ref[k]}" for k in range(64))
    near = ",".join(str(here + a * g["width"] + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
    num = {c["a2"]: str(c["id"]) for c in COUNTRIES}
    tests = [f"id not in ({near})", "country > 0", "temp is not null"]  # the app leaves out squares with no country or temperature
    if countries:
        tests.append(f"country in ({','.join(num[c] for c in countries if c in num) or 0})")
    if [c for c in without if c in num]:
        tests.append(f"country not in ({','.join(num[c] for c in without if c in num)})")
    if box:  # west, south, east, north
        r0, r1, c0, c1 = (int(x) for x in ((g["north"] - box[3]) / g["dlat"], (g["north"] - box[1]) / g["dlat"], (box[0] - g["west"]) / g["dlon"], (box[2] - g["west"]) / g["dlon"]))
        tests.append(f"id between {r0 * g['width']} and {(r1 + 1) * g['width']} and mod(id, {g['width']}) between {c0} and {c1}")
    if leave_out:  # country numbers, for comparing with the app
        tests.append(f"country not in ({','.join(map(str, leave_out))})")
    if climate != "any" and temp is not None:
        far = "temp - {0}" if climate == "warmer" else "{0} - temp"
        tests.append(f"{far.format(int(temp))} > {float(by_min) * 100}")
        if by_max is not None:
            tests.append(f"{far.format(int(temp))} <= {float(by_max) * 100}")
    if min_c is not None:
        tests.append(f"temp >= {float(min_c) * 100}")
    if max_c is not None:
        tests.append(f"temp <= {float(max_c) * 100}")
    r = bq(f"select id, {dot} - {128 * int(ref.sum())} as score, temp from change.{LOOKS_TABLE} where {' and '.join(tests)} order by score desc, id limit 10000")
    gap, out = max(int((8 if box else 50) / (g["dlon"] * 111)), 2), []
    for i, s, t in r:
        a, b = divmod(int(i), g["width"])
        if all(abs(a - o["row"]) + abs(b - o["col"]) >= gap for o in out):
            out.append(dict(row=a, col=b, lat=g["north"] - (a + .5) * g["dlat"], lon=g["west"] + (b + .5) * g["dlon"],
                            score=int(s), warmer=None if t is None or temp is None else (int(t) - int(temp)) / 100))
            if len(out) == n:
                break
    return out


def looks_any(points, n=10, each=3):
    """Places like any of these points, at most a few per country and none within 50 km of a point. Each says which point it is most like.
    The best score over all points counts, as in the app's Go code."""
    g, width = LOOKS, LOOKS["width"]
    around = {}
    for k, (lat, lon) in enumerate(points):
        row, col = int((g["north"] - lat) / g["dlat"]), int((lon - g["west"]) / g["dlon"])
        for a in range(-3, 4):
            for b in range(-3, 4):
                around.setdefault((row + a) * width + col + b, []).append((a * a + b * b, k))
    r = bq(f"select id, {','.join(COLS)} from change.{LOOKS_TABLE} where id in ({','.join(map(str, around))})")
    best = {}
    for x, v in zip(r, unpack([x[1:] for x in r]) if r else []):
        for far, k in around[int(x[0])]:
            if k not in best or far < best[k][0]:
                best[k] = far, v.astype(int)
    if not best:
        return None
    use = sorted(best)
    refs = np.array([best[k][1] for k in use])
    dots = ["+".join(f"((c{k // 8} >> {8 * (k % 8)}) & 255) * {ref[k]}" for k in range(64)) + f" - {128 * int(ref.sum())}" for ref in refs]
    top = f"greatest({', '.join(dots)})" if len(dots) > 1 else dots[0]
    r = bq(f"select id, country, {','.join(COLS)} from change.{LOOKS_TABLE} where country > 0 and temp is not null order by {top} desc, id limit 20000")
    like = (unpack([x[2:] for x in r]) @ refs.T).argmax(1)
    out, count, known = [], Counter(), [(lon, lat) for lat, lon in points]
    for x, k in zip(r, like):
        a, b = divmod(int(x[0]), width)
        lat, lon = g["north"] - (a + .5) * g["dlat"], g["west"] + (b + .5) * g["dlon"]
        if count[x[1]] < each and km((lon, lat), known + [(o["lon"], o["lat"]) for o in out]).min() > 50:
            count[x[1]] += 1
            out.append(dict(row=a, col=b, lat=lat, lon=lon, warmer=None, like=use[k]))
            if len(out) == n:
                break
    return out


if __name__ == "__main__":
    t0 = time.time()
    spec = agent.understand(sys.argv[1])
    print(json.dumps({k: spec[k] for k in ("mode", "decision", "message", "what", "title", "countries", "since")}, ensure_ascii=False))
    if spec["decision"] == "search" and spec["mode"] == "changed":
        e = agent.examples(spec, log=lambda m, s=0: print(f"  {s:5.1f}s {m}", flush=True))["good"]
        found, checks = search(spec["what"], spec["lookalikes"], spec["countries"], [(p["vector"][1] - p["vector"][0]) / STEP for p in e],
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
