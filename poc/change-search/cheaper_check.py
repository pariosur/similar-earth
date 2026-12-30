"""Can the picture check cost less? Compares cheaper models and settings with the one in use, on places graded before.

Usage: cheaper_check.py places | pilot | run | score

Two sets. "eye": places the searches showed, graded by eye (key_*.json and right_*.json). Flash accepted them once, so this set favours Flash.
"map": places in Peru and Spain graded with maps of mines and solar farms, not chosen by any model's answer.
Fixed before the first run, December 30, 2026:
  pass = on each set, the share of right calls is at most 3 points below the setup in use.
  "two steps": decision-2 throws out places it is sure about, and Flash looks at the rest. Its limit is set on half of the places,
  as the highest one that keeps 98% of the right places Flash accepts, and is scored on the other half.
"""
import base64
import collections
import glob
import hashlib
import io
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
from PIL import Image

sys.path.insert(0, __file__.rsplit("/poc/", 1)[0] + "/change")
import agent
import judge as J

OUT = J.ROOT + "../out/"
F, L5, D2 = "gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-decision-2"
# name: model, thinking, picture size, dollars per million tokens in and out in December 2026, and from January 2027
WAYS = {"in use": (F, None, None, (.75, 3.75), (1.5, 7.5)), "Flash, less thinking": (F, "LOW", None, (.75, 3.75), (1.5, 7.5)),
        "Flash, less thinking, smaller pictures": (F, "LOW", "MEDIA_RESOLUTION_MEDIUM", (.75, 3.75), (1.5, 7.5)),
        "3.5 Flash-Lite": (L5, None, None, (.3, 2.5), (.3, 2.5)), "3.5 Flash-Lite, more thinking": (L5, "MEDIUM", None, (.3, 2.5), (.3, 2.5)),
        "decision-2": (D2, None, None, (.1, 0), (.1, 0))}
CAP = 2.9  # real dollars, all runs together
lock, bill = threading.Lock(), [0.0]


# from the runs that were graded. The two reservoir runs had a list each, joined here
LIKE = {"a-gold-mine": ["quarries", "gravel pits", "open-cast copper mines", "construction sites", "deforested clearings", "landslides"],
        "a-solar-farm": ["dark agricultural plastic sheeting", "fish ponds", "greenhouses", "industrial warehouse roofs"],
        "a-reservoir": ["natural lakes", "seasonal floodplains", "fish farm ponds", "tailings ponds", "river bends", "flooded wetlands"]}
NAMES = {k: sorted({k.replace("-", " "), *v}) + ["something else", "nothing new", "too unclear"] for k, v in LIKE.items()}


def places():
    rng, out = np.random.default_rng(5), []
    for kind, what, most in (("gold", "a-gold-mine", 20), ("solar", "a-solar-farm", 15), ("reservoir", "a-reservoir", 45), ("reservoir_rest", "a-reservoir", 45)):
        key, right = json.load(open(f"{OUT}key_{kind}.json")), set(json.load(open(f"{OUT}right_{kind}.json")))
        at = [i for i, k in enumerate(key) if k["found"]]
        for i in rng.permutation(at)[:most]:
            out.append(dict(set="eye", kind=kind, what=what, lon=key[i]["lon"], lat=key[i]["lat"], b=2025, right=bool(i in right), names=NAMES[what]))
    from rasterio.warp import transform
    for what, (labels, crs, x0, y0) in {"a-solar-farm": ("data/spain/data/labels_320.npz", "EPSG:32630", 172320, 4014080), "a-gold-mine": ("data/labels_320.npz", "EPSG:32719", 90400, 8443520)}.items():
        z = np.load(J.ROOT + "../../" + labels)
        new, near, found = z["new"], z["new"] + z["old"] + z["f2025"] + z["f2026"], {True: [], False: []}
        for f in sorted(glob.glob(f"{J.ROOT}answer_{F}_{what}_*.json")):
            lon, lat = map(float, re.search(r"_(-?[\d.]+)_(-?[\d.]+)\.json$", f).groups())
            x, y = transform("EPSG:4326", crs, [lon], [lat])
            r, c = int((y[0] - y0) // 320), int((x[0] - x0) // 320)
            if 0 <= r < new.shape[0] and 0 <= c < new.shape[1] and (new[r, c] >= .05 or near[r, c] < .005):
                found[bool(new[r, c] >= .05)].append((lon, lat))
        for right, spots in found.items():
            for i in rng.permutation(len(spots))[:25]:
                out.append(dict(set="map", kind=what[2:], what=what, lon=spots[i][0], lat=spots[i][1], b=2024, right=right, names=NAMES[what]))
    return out


def shots(p):
    out = []
    for y in (2018, p["b"]):
        buf = io.BytesIO()
        J.picture(p["lon"], p["lat"], y).crop((192, 192, 576, 576)).resize((768, 768), Image.LANCZOS).save(buf, "PNG")
        out.append(base64.b64encode(buf.getvalue()).decode())
    return out


def ask(way, p):
    model, think, size, now, later = WAYS[way]
    f = f"{J.ROOT}cheap_{hashlib.md5(json.dumps([way, p['what'], p['lon'], p['lat'], p['b'], p['names']]).encode()).hexdigest()}.json"
    try:
        return json.load(open(f))
    except FileNotFoundError:
        pass
    text, head = agent.NAME.format(wide=1.3).format(a=2018, b=p["b"]), {"Authorization": "Bearer " + J.token("gcp"), "x-goog-user-project": J.PROJECT}
    pics, base = shots(p), f"https://aiplatform.googleapis.com/v1beta1/projects/{J.PROJECT}/locations/global/"
    with lock:
        if bill[0] > CAP:
            raise RuntimeError("spending cap reached")
    t = time.time()
    if model == D2:
        q = text[:text.index("before:")] + "What appeared in the box, or covering part of it, between the two dates?" + text[text.index("\nUse the whole"):]
        r = J.fetch(base + "decisions", {"model": model, "input": [{"type": "image", "data": x, "mime_type": "image/png"} for x in pics],
                    "questions": {"kind": {"type": "choice", "instructions": q, "criteria": {n: n for n in p["names"]}}}}, head)
        a, i, o = r["answers"]["kind"], r["usage"]["total_input_tokens"], 0
        out = dict(kind=a["choice"], p=a["probabilities"].get(p["what"].replace("-", " "), 0))
    else:
        conf = {"responseMimeType": "application/json", "responseSchema": agent.obj(before=agent.STR, after=agent.STR, kind={"type": "STRING", "enum": p["names"]}), "temperature": 0}
        conf.update({"thinkingConfig": {"thinkingLevel": think}} if think else {}, **({"mediaResolution": size} if size else {}))
        r = J.fetch(base + f"publishers/google/models/{model}:generateContent", {"generationConfig": conf, "contents": [{"role": "user", "parts": [
            {"inlineData": {"mimeType": "image/png", "data": x}} for x in pics] + [{"text": text}]}]}, head)
        u = r["usageMetadata"]
        i, o = u["promptTokenCount"], u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)
        out = json.loads(r["candidates"][0]["content"]["parts"][-1]["text"])
    out.update(seconds=time.time() - t, tokens=[i, o], now=(i * now[0] + o * now[1]) / 1e6, later=(i * later[0] + o * later[1]) / 1e6)
    with lock:
        bill[0] += out["now"]
    json.dump(out, open(f, "w"))
    return out


def spent():
    return sum(json.load(open(f))["now"] for f in glob.glob(J.ROOT + "cheap_*.json"))


def line(name, ps, yes, cost, base=None):
    """One row for each set: right calls, right places kept, wrong places let in."""
    out, ok = f"{name:44}", True
    for part in ("eye", "map"):
        k = [i for i, p in enumerate(ps) if p["set"] == part]
        r, y = np.array([ps[i]["right"] for i in k]), np.array([yes[i] for i in k])
        right = 100 * np.mean(r == y)
        if base:
            ok &= right >= base[part] - 3
        out += f" | {part}: right {right:5.1f}%, kept {100 * y[r].mean():5.1f}%, let in {100 * y[~r].mean():5.1f}%"
        line.last[part] = right
    print(out + f" | ${np.mean(cost):.5f}" + ("" if not base else "  PASS" if ok else "  FAIL"))


line.last = {}


def score(todo):
    r = {w: [ask(w, p) for p in todo] for w in WAYS}
    what = [p["what"].replace("-", " ") for p in todo]
    yes = {w: [a["kind"] == n for a, n in zip(r[w], what)] for w in WAYS}
    line("in use", todo, yes["in use"], [a["later"] for a in r["in use"]])
    base = dict(line.last)
    for w in list(WAYS)[1:]:
        line(w, todo, yes[w], [a["later"] for a in r[w]], base)
    for part, kind in sorted({(p["set"], p["kind"]) for p in todo}):
        k = [i for i, p in enumerate(todo) if (p["set"], p["kind"]) == (part, kind)]
        print(f"  {part} {kind:15} {len(k):3} places, right calls:", ", ".join(f"{w} {sum(yes[w][i] == todo[i]['right'] for i in k)}" for w in WAYS))
    print("seconds, middle:", {w: round(float(np.median([a["seconds"] for a in r[w]])), 1) for w in WAYS})
    set_on, test = range(0, len(todo), 2), range(1, len(todo), 2)
    for w in ("in use", "Flash, less thinking", "Flash, less thinking, smaller pictures"):
        good = sorted(r["decision-2"][i]["p"] for i in set_on if todo[i]["right"] and yes[w][i])
        limit = good[int(.02 * len(good))]
        ps, asked = [todo[i] for i in test], [r["decision-2"][i]["p"] >= limit for i in test]
        print(f"two steps, limit {limit:.3f}, Flash still looks at {100 * np.mean(asked):.0f}%. Other half only:")
        line("  " + w, ps, [yes[w][i] for i in test], [r[w][i]["later"] for i in test])
        line("  decision-2, then " + w, ps, [a and yes[w][i] for a, i in zip(asked, test)], [r["decision-2"][i]["later"] + a * r[w][i]["later"] for a, i in zip(asked, test)], dict(line.last))


if __name__ == "__main__":
    todo = places()
    print(collections.Counter((p["set"], p["kind"], "right" if p["right"] else "wrong") for p in todo))
    bill[0] = spent()
    if sys.argv[1] == "pilot":
        for w in WAYS:
            for p in (todo[0], todo[-1]):
                try:
                    r = ask(w, p)
                    print(f"{w:40} {p['what']} right={p['right']} -> {r['kind']} p={r.get('p')} tokens {r['tokens']} {r['seconds']:.1f}s now ${r['now']:.5f} later ${r['later']:.5f}")
                except Exception as e:
                    print(w, "FAILED", repr(e)[:500])
    if sys.argv[1] == "run":
        t0, bad = time.time(), collections.Counter()
        with ThreadPoolExecutor(40) as ex:
            jobs = {ex.submit(ask, w, p): w for p in todo for w in WAYS}
            for j in as_completed(jobs):
                if j.exception():
                    bad[jobs[j], repr(j.exception())[:120]] += 1
        print(f"{time.time() - t0:.0f} s, failed: {dict(bad)}")
    if sys.argv[1] == "score":
        score(todo)
    print(f"spent in all ${spent():.2f}")
