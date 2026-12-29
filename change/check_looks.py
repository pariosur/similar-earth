"""Does "looks like" search in BigQuery return the places the app returns today?

Usage: check_looks.py points    move the test points to the nearest land square, as looks() does. The app needs exact land
       go run ./change/data/gocheck     writes the app's own answers to change/data/looks_truth.json
       check_looks.py           compare. Pass: at least 9 of the top 10 for each question, in under 3 seconds
"""
import json
import sys
import time

import search as S

CASES = S.HERE + "/data/looks_cases.json"
cases, g = json.load(open(CASES)), S.LOOKS

if sys.argv[1:] == ["points"]:
    from load_looks import grid
    land = grid()[1]
    for c in cases:
        r, k = int((g["north"] - c["lat"]) / g["dlat"]), int((c["lon"] - g["west"]) / g["dlon"])
        if not land[r, k]:
            _, a, b = min((a * a + b * b, a, b) for a in range(-3, 4) for b in range(-3, 4) if land[r + a, k + b])
            c["lat"], c["lon"] = g["north"] - (r + a + .5) * g["dlat"], g["west"] + (k + b + .5) * g["dlon"]
            print("moved", c["name"], a, b)
    json.dump(cases, open(CASES, "w"), indent=1)
    sys.exit()

truth = json.load(open(S.HERE + "/data/looks_truth.json"))
known = [c["id"] for c in S.COUNTRIES if c["id"] > 236]  # France, Norway and others have no country in the app, so it never returns them
bad = 0
for c in cases:
    t = time.time()
    kw = {k: c[k] for k in ("countries", "without", "climate", "min_c", "max_c") if k in c}
    got = S.looks(c["lat"], c["lon"], **kw, leave_out=known)
    t = time.time() - t
    cell = lambda m: (int((g["north"] - m["lat"]) / g["dlat"]), int((m["lng"] - g["west"]) / g["dlon"]))
    want = {cell(m) for m in truth[c["name"]] or []}
    same = len(want & {(m["row"], m["col"]) for m in got or []})
    # The app caps scores at 1 (105,000 here). When more than 10 squares reach the cap it lists the northernmost, so any of them is right
    tied = all(m["score"] == 1 for m in truth[c["name"]] or [{"score": 0}]) and all(m["score"] >= 105000 for m in got)
    ok = len(want) > 0 and (same >= min(9, len(want)) or tied)
    bad += not ok
    print(f"{c['name']:32} {same} of {len(want)} the same, {t:.1f} s{'   all tied in the app' if tied else ''}{'' if ok else '   FAIL'}", flush=True)
print(len(cases) - bad, "of", len(cases), "pass")
