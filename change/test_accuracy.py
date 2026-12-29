"""Run the whole search for three changes in South America, 5 starts each, and save what it would show.

Usage: test_accuracy.py run gold|solar|reservoir|reservoir_rest|reservoir_asia|reservoir_local
       test_accuracy.py sheets KIND    pictures to grade blind: the results mixed with as many random changed places
       test_accuracy.py grade KIND 3,7,12    numbers that are right, all others wrong. Prints the score of each start
The examples come from agent.py runs saved in poc/change-search/data/out. At least two starts use another continent.
Places within 5 km of an example are left out, so nothing is graded that the agent had already found.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import search as S
import judge

OUT = S.HERE + "/../poc/change-search/data/out/"
AREA = [c["a2"] for c in S.COUNTRIES if c["continent"] == "South America" and c["a2"]] + ["FR"]
CASES = {
    "gold": ("a gold mine", AREA, ["gold-mines-in-peru", "gold-mines-in-brazil", "gold-mines-in-guyana", "gold-mines-in-ghana", "gold-mines-in-indonesia"]),
    "solar": ("a solar farm", AREA, ["solar-farms-in-chile", "solar-farms-in-brazil", "solar-farms-in-argentina", "solar-farms-in-spain", "solar-farms-in-india"]),
    "reservoir": ("a reservoir", ["BR"], ["reservoirs-in-brazil", "reservoirs-in-argentina", "reservoirs-in-spain", "reservoirs-in-morocco", "reservoirs-in-india"]),
}
CASES["reservoir_rest"] = ("a reservoir", [a for a in AREA if a != "BR"], CASES["reservoir"][2])  # nothing was tuned on this area
CASES["reservoir_asia"] = ("a reservoir", ["TH", "VN", "LA", "KH"], CASES["reservoir"][2])  # chosen before the naming check had been tried there
CASES["reservoir_local"] = ("a reservoir", CASES["reservoir_asia"][1], ["reservoirs-in-southeast-asia"])  # examples from the area searched, as in real use
TABLE = dict.fromkeys(["reservoir_asia", "reservoir_local"], "change.southeast_asia")
ASKED = {"gold": "new gold mines in South America", "solar": "new solar farms in South America", "reservoir": "new reservoirs in Brazil",
         "reservoir_rest": "new reservoirs in South America", "reservoir_asia": "new reservoirs in Thailand, Vietnam, Laos and Cambodia"}
ASKED["reservoir_local"] = ASKED["reservoir_asia"]


def one(kind, start, lookalikes, log):
    what, area, _ = CASES[kind]
    e = json.load(open(f"{OUT}agent_new-{start}.json"))["good"]
    good = [(np.array(p["vector"][1]) - np.array(p["vector"][0])) / S.STEP for p in e]
    t = time.time()
    found, checks = S.search(what, lookalikes, area, good, [(p["lon"], p["lat"]) for p in e], log=lambda m: log(f"{start:24} {m}"), table=TABLE.get(kind, S.TABLE))
    for c in checks:
        c["v"] = None
    return dict(start=start, examples=len(e), seconds=time.time() - t, found=[{k: c[k] for k in ("lon", "lat", "change", "round")} for c in found],
                checks=checks, cost=sum(c["cost"] for c in checks))


def run(kind):
    like = S.agent.understand(ASKED[kind])["lookalikes"]
    print(kind, "is not", like, flush=True)
    judge.MAX_DOLLARS = 1.4
    with ThreadPoolExecutor(3) as ex:
        r = list(ex.map(lambda s: one(kind, s, like, lambda m: print(m, flush=True)), CASES[kind][2]))
    json.dump(r, open(f"{OUT}accuracy_{kind}.json", "w"))
    for x in r:
        print(f"{kind} {x['start']:24} {x['examples']} examples, {len(x['found'])} shown, {len(x['checks'])} checked, {x['seconds']:.0f} s, ${x['cost']:.2f}")
    print(f"BigQuery {S.billed[0] / 1e9:.0f} GB")


def sheets(kind, across=6, down=4, side=290):  # shows the middle 1.3 km. The full 2.5 km was too small to recognise small sites
    from PIL import Image, ImageDraw
    from judge import picture
    def middle(p):
        return p.crop((p.width // 4, p.width // 4, p.width * 3 // 4, p.width * 3 // 4))
    spots = []
    for x in json.load(open(f"{OUT}accuracy_{kind}.json")):
        for f in x["found"]:
            if not spots or S.km((f["lon"], f["lat"]), spots).min() > 1:  # several starts find the same place
                spots.append((f["lon"], f["lat"]))
    n = len(spots)
    ids = [int(r[0]) for r in S.bq(f"select id from {TABLE.get(kind, S.TABLE)}_sample {S.where(CASES[kind][1])} order by farm_fingerprint(concat(cast(id as string), 'grade')) limit {n}")]
    spots += [tuple(p) for p in S.spots(ids)]
    order = np.random.default_rng(11).permutation(len(spots))
    key = [dict(lon=spots[i][0], lat=spots[i][1], found=bool(i < n)) for i in order]
    json.dump(key, open(f"{OUT}key_{kind}.json", "w"))
    with ThreadPoolExecutor(16) as ex:
        im = list(ex.map(lambda j: middle(picture(j[0]["lon"], j[0]["lat"], j[1])).resize((side, side), Image.LANCZOS), [(k, y) for k in key for y in (2018, 2025)]))
    for s in range(0, len(key), across * down):
        out = Image.new("RGB", (across * (side + 6), down * (2 * side + 12)), "white")
        for i in range(s, min(s + across * down, len(key))):
            x, y = (i - s) % across * (side + 6), (i - s) // across * (2 * side + 12)
            out.paste(im[2 * i], (x, y))
            out.paste(im[2 * i + 1], (x, y + side))
            d = ImageDraw.Draw(out)
            d.rectangle((x, y, x + 34, y + 16), fill="black")
            d.text((x + 4, y + 3), str(i), fill="white")
        out.save(f"{OUT}blind_{kind}_{s // (across * down)}.png")
    print(kind, n, "different places found,", len(key), "to grade, with", (len(key) - 1) // (across * down) + 1, "sheets")


def grade(kind, right):
    right, key = {int(i) for i in right.split(",")}, json.load(open(f"{OUT}key_{kind}.json"))
    at = [(k["lon"], k["lat"]) for k in key]
    print("random places called right:", sum(i in right and not k["found"] for i, k in enumerate(key)), "of", sum(not k["found"] for k in key))
    for x in json.load(open(f"{OUT}accuracy_{kind}.json")):
        ok = [int(np.argmin(S.km((f["lon"], f["lat"]), at))) in right for f in x["found"]]
        print(f"{x['start']:24} {sum(ok)} of {len(ok)} right")


if __name__ == "__main__":
    dict(run=run, sheets=sheets, grade=grade)[sys.argv[1]](*sys.argv[2:])
