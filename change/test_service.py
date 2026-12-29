"""Checks the service's rules with Gemini, BigQuery and pictures replaced by stand-ins. Free. Usage: test_service.py"""
import os
import tempfile
from types import SimpleNamespace

os.environ.update(CHANGE_SAVED=tempfile.mkdtemp(), CHANGE_DAY_LIMIT="2")
import numpy as np
from fastapi import HTTPException

import service as V

spec = dict(cost=.002, decision="search", mode="changed", message="", options=[], what="a gold mine", title="New gold mines in Peru",
            countries=["PE"], since=2018, lookalikes=["quarries"])
runs, tables = [], []


def examples(s, n=6):
    runs.append(s["countries"])
    V.judge.bill[0] += .1
    return dict(good=[dict(name="x", lat=1, lon=i, source="", vector=np.ones((2, 64)) * i) for i in range(n)], cost=.1)


def search(what, like, countries, good, known, table, after, want):
    tables.append((table, len(good), len(known)))
    yes = [dict(id=i, lat=1.0, lon=float(i), change="a mine", cost=.05) for i in range(3)]
    V.judge.bill[0] += .05
    after(yes[:1], yes[:1])
    V.judge.bill[0] += .1
    after(yes, yes)
    return yes, yes


slow = V.agent.ThreadPoolExecutor(2)
late = [slow.submit(V.time.sleep, 1), slow.submit(lambda: 5)]
assert [j.result() for j in V.agent.done_by(late, .3)] == [5], "one stuck answer does not hold up the rest"
V.agent.understand = lambda q, saved: dict(spec)
V.agent.examples, V.S.search = examples, search
V.names.near = lambda *_: dict(name="Near X", region="R", country="C")
V.start = lambda name: V.work(name)  # at once, not in a thread
ask, visitor = lambda: V.ask(V.Ask(question="secret words")), lambda ip: SimpleNamespace(client=SimpleNamespace(host=ip))


def refused(f, code):
    try:
        f()
    except HTTPException as e:
        return e.status_code == code
    return False


name = ask()["id"]
d = V.one(name)
assert (name, d["status"], len(d["places"])) == ("gold-mine-pe", "done", 3), d
assert abs(V.spend(0) - (.002 + .1 + .15)) < 1e-9, "each check is charged once"
assert "secret" not in str(V.load(name)) and "spec" not in d and "vector" not in str(d)
ask()
assert len(runs) == 1, "a saved search is not run again"

for ip in ("1", "1", "2"):
    assert len(V.one(name)["places"]) == 3  # one visitor flagging twice does not hide it
    V.flag(name, V.Flag(place="0"), visitor(ip))
assert [p["place"] for p in V.one(name)["places"]] == ["1", "2"]
assert refused(lambda: V.flag(name, V.Flag(place="99"), visitor("1")), 404) and refused(lambda: V.one("../x"), 404)

spec.update(countries=["CL"])
V.agent.examples = lambda s: examples(s, 2)
name = ask()["id"]
assert tables[-1] == ("change.world", 8, 2) and "less certain" in V.one(name)["note"], "few examples: borrow from the same change elsewhere"

spec.update(countries=[], what="a dam")
V.agent.examples = lambda s: examples(s, 0)
assert V.one(ask()["id"])["status"] == "none"
V.agent.examples = examples
ask()
assert tables[-1][0] == "change.world_small", "a search with no country uses the small table, and one that found nothing can be tried again"

def rounds(what, like, countries, good, known, table, after, want):
    yes = []
    while len(yes) < want:
        yes += [dict(id=len(yes) + i, lat=1.0, lon=1.0, change="a dam", cost=.01) for i in range(12)]
        after(yes[:20], yes)
    return yes[:20], yes


V.S.search = rounds
spec.update(countries=["UY"])
name = ask()["id"]
d = V.one(name)
assert (len(d["places"]), d["more"]) == (10, True), "10 at first"
V.S.search = lambda *a, **k: 1 / 0
V.more(name)
d = V.one(name)
assert (d["status"], len(d["places"]), d["more"]) == ("done", 10, True), "a failed try for more keeps the 10"
V.S.search = rounds
V.more(name)
d = V.one(name)
assert (len(d["places"]), d["more"]) == (20, False), "20 at most"
assert not V.one("gold-mine-pe")["more"], "nothing more to find"

V.S.search = lambda *a, **k: 1 / 0
spec.update(countries=["BO"])
assert V.one(ask()["id"])["status"] == "failed"

V.S.looks = lambda *a, n: [dict(row=i, col=0, lat=1.0, lon=1.0, score=1, warmer=1.5) for i in range(n)]
d = V.ask(V.Ask(lat=1, lon=2))
assert (d["mode"], len(d["places"]), d["more"], V.more(d["id"])["status"], len(V.one(d["id"])["places"])) == ("looks", 10, True, "done", 20)
V.S.looks = None
assert V.ask(V.Ask(lat=1, lon=2))["id"] == d["id"], "the same place again is free"
V.judge.picture = lambda lon, lat, year, box: V.judge.Image.new("RGB", (8, 8))
assert V.picture(d["id"], "3-0", 2020).media_type == V.picture(d["id"], "e0", 2025).media_type == "image/jpeg"
assert all(refused(lambda: V.picture(d["id"], *a), 404) for a in (("99-0", 2020), ("e1", 2020), ("3-0", 2017)))
assert refused(lambda: V.ask(V.Ask(question=" ")), 422)

V.spend(1.5 - V.spend(0))
spec.update(countries=["EC"])
assert refused(ask, 429), "no new search when it could pass the day's limit"
spec.update(countries=["PE"], what="a gold mine")
assert ask()["status"] == "done", "saved ones still work"
print("all good")
