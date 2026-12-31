"""Checks the service's rules with Gemini, BigQuery and pictures replaced by stand-ins. Free. Usage: test_service.py"""
import json
import os
import tempfile
from types import SimpleNamespace

os.environ.update(CHANGE_SAVED=tempfile.mkdtemp(), CHANGE_DAY_LIMIT="3")
import numpy as np
from fastapi import HTTPException

import service as V  # noqa: E402

spec = dict(cost=.002, decision="search", mode="changed", message="", options=[], what="a gold mine", title="New gold mines in Peru",
            countries=["PE"], since=2018, lookalikes=["quarries"], narrower=["Madre de Dios"])
runs, tables = [], []


def examples(s, n=6, count=None):
    runs.append(s["countries"])
    V.judge.bill[0] += .1
    return dict(good=[dict(name="x", lat=len(runs), lon=i, source="", vector=np.ones((2, 64)) * i) for i in range(n)], cost=.1)


def search(what, like, countries, good, known, table, after, want, each, box, since, keep):
    assert keep([(1.0, 2.0), (3.0, 4.0)]).all(), "a whole country keeps everything"
    tables.append((table, len(good), len(known)))
    assert each == (None if countries else 3), "a worldwide search must not be all one country"
    yes = [dict(id=i, lat=1.0, lon=float(i), change="a mine", cost=.05) for i in range(3)]
    V.judge.bill[0] += .05
    after(yes[:1], yes[:1])
    V.judge.bill[0] += .1
    after(yes, yes)
    return yes, yes


slow = V.agent.ThreadPoolExecutor(2)
late = [slow.submit(V.time.sleep, 1), slow.submit(lambda: 5)]
assert [j.result() for j in V.agent.done_by(late, .3)] == [5], "one stuck answer does not hold up the rest"
V.agent.understand = lambda q, saved, looks: dict(spec)
V.agent.examples, V.S.search = examples, search
V.names.near = lambda lat, *_: dict(name="Near X", region=f"R{lat}", country="C")
V.start = lambda name: V.work(name)  # at once, not in a thread
def yes(r, **k):  # to the examples of a change search
    if "id" in r and V.one(r["id"])["status"] == "check":  # it ran at once, so r is already old
        r = V.ask(V.Ask(go=r["id"], agree=True, **k))
    return r


ask, visitor = lambda: yes(V.ask(V.Ask(question="secret words", sure=True))), lambda ip: SimpleNamespace(client=SimpleNamespace(host=ip), cookies={})


def refused(f, code):
    try:
        f()
    except HTTPException as e:
        return e.status_code == code
    return False


calls = []
def hangs():
    calls.append(1)
    return V.time.sleep(1) if len(calls) == 1 else "quick"
assert V.agent.hurry(hangs, .1, 3) == "quick", "a call that hangs is asked again"
assert V.agent.hurry(lambda: calls.append(1) or (5 if len(calls) == 4 else 1 / 0), .1, 3) == 5, "and one that breaks"

d = V.ask(V.Ask(question="secret words"))
assert (d["status"], d["go"], d["options"], V.saved(), runs) == ("confirm", "gold-mine-pe", ["Madre de Dios"], [], []), "it asks before it spends"
assert refused(lambda: V.ask(V.Ask(go="nothing-like-it")), 404) and refused(lambda: V.ask(V.Ask(go="../x")), 404)
assert V.ask(V.Ask(go=d["go"]))["id"] == "gold-mine-pe" and runs == [["PE"]]
name = ask()["id"]
d = V.one(name)
assert (name, d["status"], len(d["places"])) == ("gold-mine-pe", "done", 3), d
assert abs(V.spend(0) - (2 * .002 + .1 + .15)) < 1e-9, "each check is charged once"
was, mine = V.spend(0), V.ME
V.ME = "another"
V.spend(.5)
V.ME = mine
assert abs(V.spend(0) - was - .5) < 1e-9, "what other copies spent counts too"
V.ME = "another"
V.spend(-.5)
V.ME = mine
assert "secret" not in str(V.load(name)) and "spec" not in d and "vector" not in str(d)
ask()
assert len(runs) == 1, "a saved search is not run again"

def member(who):
    V.save("_person-g" + who, dict(id="g" + who, email=who + "@x.y", name=who, searches={}))
    V.save("_session-" + V.people.digest(who), dict(person="g" + who, until=V.time.time() + 999))
    return SimpleNamespace(client=SimpleNamespace(host="1"), cookies={V.people.COOKIE: who})


V.HOME.remove(name)
for who in (visitor("1"), visitor("2"), visitor("3"), member("ana"), member("ana"), member("bob")):
    assert len(V.one(name)["places"]) == 3, "neither people without an account nor one person twice can hide a place"
    V.flag(name, V.Flag(place="0"), who)
V.HOME.append(name)
assert len(V.one(name)["places"]) == 3, "nobody can empty the home page"
V.HOME.remove(name)
V.save(name, dict(V.load(name), status="running"))
assert refused(lambda: V.flag(name, V.Flag(place="1"), member("ana")), 409), "not while another copy writes the file"
V.save(name, dict(V.load(name), status="done"))
assert [p["place"] for p in V.one(name)["places"]] == ["1", "2"]
assert refused(lambda: V.flag(name, V.Flag(place="99"), visitor("1")), 404) and refused(lambda: V.one("../x"), 404)

spec.update(countries=["CL"])
V.agent.examples = lambda s, count: examples(s, 2)
name = ask()["id"]
assert tables[-1] == ("change.world", 8, 2) and "less certain" in V.one(name)["note"], "few examples: borrow from the same change elsewhere"

spec.update(countries=["FJ"])
V.DAY_LIMIT = 9  # until the limits are tested below
V.agent.examples = examples
V.ask(V.Ask(question="mines", sure=True))
d, n = V.ask(V.Ask(question="mines", sure=True)), len(tables)
assert d["status"] == "check" and len(d["examples"]) == 6 and not d["places"] and V.ask(V.Ask(question="mines", sure=True)) == d and len(tables) == n, "it shows the examples and waits"
assert yes(d, leave_out=[f"e{i}" for i in range(5)])["status"] in ("done", "running")
V.save(d["id"], dict(V.load(d["id"]), status="check", places=[], examples=V.load(d["id"])["examples"][:2]))
assert yes(d, leave_out=["e0", "e1"])["status"] == "ask" and V.one(d["id"])["status"] == "check", "nothing left to compare with"
yes(d, leave_out=["e0", "e7", "../x"])
assert [e["place"] for e in V.one(d["id"])["examples"]] == ["e1"] and tables[-1][2] == 1, "the one they took out is not used, and the other keeps its number"
assert V.ask(V.Ask(go=d["id"], agree=True)).get("status") != "check"

spec.update(countries=[], what="a dam")
r = ask()
assert (r["status"], r["options"][-1]) == ("ask", "Anywhere in the world"), "the whole world only if they say so"
spec.update(worldwide=True)
V.agent.examples = lambda s, count: examples(s, 0)
assert V.one(ask()["id"])["status"] == "none"
V.agent.examples = examples
ask()
assert tables[-1][0] == "change.world_small", "a search with no country uses the small table, and one that found nothing can be tried again"

def rounds(what, like, countries, good, known, table, after, want, each, box, since, keep):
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
V.more(name, visitor("1"))
d = V.one(name)
assert (d["status"], len(d["places"]), d["more"]) == ("done", 10, True), "a failed try for more keeps the 10"
V.S.search = rounds
V.more(name, visitor("1"))
d = V.one(name)
assert (len(d["places"]), d["more"]) == (20, False), "20 at most"
assert not V.one("gold-mine-pe")["more"], "nothing more to find"

V.S.search = lambda *a, **k: 1 / 0
spec.update(countries=["BO"])
name = ask()["id"]
assert (V.one(name)["status"], V.load(name)["tries"], V.load(name)["error"][:4]) == ("failed", 2, "Zero"), "it tries twice, and keeps the reason"
once = [1 / 1, 0]
V.S.search = lambda *a, **k: 1 / once.pop() if len(once) == 2 else search(*a, **k)
assert V.one(ask()["id"])["status"] == "done", "one hiccup is not a failed search"
with V.lock:
    V.save("loop", dict(V.load(name), id="loop", status="running", tries=9))
V.work("loop")
assert V.one("loop")["status"] == "failed", "a search that kills the service is not started forever"
os.remove(f"{V.SAVED}/loop.json")

V.start = lambda name: V.compare(name) if V.load(name).get("mode") == "looks" else V.work(name)
V.S.looks = lambda *a, n, **k: [dict(row=i, col=0, lat=float(i), lon=1.0, score=1, warmer=1.5) for i in range(n)]
V.agent.shot = lambda p: b"" if p["lat"] else 1 / 0
V.agent.gemini = lambda text, schema, pictures: (dict(order=[len(pictures), 1, 9, 1], alike="partly", shared="hills"), .01, 1)
spots = [dict(name=str(i), lat=i, lon=1) for i in range(3)]
assert V.agent.typical("Tuscany", spots) == [spots[2], spots[1]] and V.agent.typical("Tuscany", spots[:2]) == spots[1:2], "a spot with no picture is left out"
assert V.agent.alike(spots[1], spots[2], "Hills {like} these") == (1, "hills")
V.agent.alike = lambda e, p, asked: 1 / 0 if p["lat"] == 5 else (2 if p["lat"] == 3 else 0, "small fields")
d = V.ask(V.Ask(lat=1, lon=2))
assert (d["mode"], d["status"], d["more"]) == ("looks", "done", True)
assert [p["place"] for p in d["places"]] == [f"{i}-0" for i in (0, 2, 4, 6, 7, 8, 9, 10, 11, 12)], "not its own region, and not the one that looks different"
assert (d["places"][0]["change"], V.load(d["id"])["places"][10]["place"]) == ("small fields", "5-0"), "a failed comparison still shows the place"
V.more(d["id"], visitor("1"))
assert (len(V.one(d["id"])["places"]), V.one(d["id"])["more"]) == (20, False)
warm = dict(spec, mode="looks", place=1, spots=[dict(name="Tuscany", lat=9, lon=9)], without=[], climate="warmer", min_c=None, max_c=None, by_min=None, by_max=None)
V.agent.understand = lambda q, saved, looks: dict(warm)
assert (ask()["status"], ask()["message"], len(ask()["options"])) == ("ask", "How much warmer?", 3)
V.agent.typical = lambda title, spots: spots
warm.update(by_min=3, by_max=6)
two = dict(name="Umbria", lat=30, lon=9)
warm["spots"].append(two)
r = ask()
assert (r["status"], r["trying"]) == ("choose", ["Tuscany", "Umbria"]) and not V.load(r["go"]), "nothing starts before they choose"
assert refused(lambda: V.spot_picture(r["go"], 0), 404), "not checked yet"
assert V.spots(r["go"]) == dict(spots=["Tuscany", "Umbria"]) and refused(lambda: V.spots("like-x"), 404)
drawn, V.jpeg = V.jpeg, lambda lon, lat, year, box: b"%d %d" % (lat, year)
assert V.spot_picture(r["go"], 1).body == b"30 2025" and all(refused(lambda: V.spot_picture(*a), 404) for a in ((r["go"], 2), (r["go"], -1), ("like-x", 0), ("../" + r["go"], 0)))
V.jpeg = drawn
u = V.ask(V.Ask(go=r["go"], spot=1))
assert u["mode"] == "looks" and u["examples"][0]["name"] == "Umbria" and V.ask(V.Ask(go=r["go"], spot=3))["id"] == u["id"]
V.agent.typical = lambda title, spots: []
warm["title"] = "Other"
r = ask()
assert V.spots(r["go"]) == dict(spots=[]) and refused(lambda: V.ask(V.Ask(go=r["go"])), 404), "no picture shows it"
V.people.google = lambda c: dict(sub="t", email="t@x.y", name="T")
visit, tina = "a" * 20, dict(id="gtina", email="t@x.y", name="T", searches={}, known=True, address="7")
V.save("_person-gtina", {k: tina[k] for k in ("id", "email", "name", "searches")})
V.answer(V.Ask(question="Other hills", session=visit), dict(tina, id="v1", email="", known=False))
V.answer(V.Ask(question="More hills", session=visit), tina)
V.answer(V.Ask(question="Not kept", session="../../x"), tina)
t = V.load("_talk-" + visit)
assert [(x["asked"], x["said"]["status"]) for x in t["talk"]] == [(dict(question="Other hills"), "choose"), (dict(question="More hills"), "choose")] and t["person"] == "gtina", t
assert "t@x.y" not in str(t) and not any("Not kept" in open(f"{V.SAVED}/{f}").read() for f in os.listdir(V.SAVED))
V.apps.forget("gtina")
assert not V.load("_talk-" + visit), "deleting the account deletes what they asked"
V.agent.understand = lambda q, saved, looks: dict(spec, countries=["IS"], said_title="Nuevas minas", said_what="una mina", titles=dict(es="Nuevas minas", pt="Novas minas"))
r = V.ask(V.Ask(question="minas nuevas"))
assert r["mode"] == "changed", "so the page can turn to that side"
assert r["title"] == "Nuevas minas" and r["message"] == "Una mina" and V.load("_draft-" + r["go"])["title"] == spec["title"], "the answer is in their language, what is saved is not"
late = V.ask(V.Ask(question="minas nuevas", sure=True))
V.agent.understand = lambda q, saved, looks: dict(spec, countries=["IS"], since=2022, titles=dict(es="Nuevas minas", pt="Novas minas"))
since = V.ask(V.Ask(question="minas nuevas desde 2022", sure=True))
assert (late["titles"]["es"], since["titles"]["pt"], since["title"]) == ("Nuevas minas", "Novas minas desde 2022", spec["title"] + " since 2022"), "and the page can show the title in its own language"
assert V.tile(V.load(late["id"]))["titles"]["pt"] == "Novas minas"
carrots = dict(spec, mode="looks", crop=True, title="Carrots in Antioquia", countries=["CO"], box=[-77, 5, -74, 9], towns=["From memory"], towns_message="Where?", spots=[dict(name="a", lat=6, lon=-75)],
               place=dict(name="a", lat=6, lon=-75), without=[], climate="any", min_c=None, max_c=None, by_min=None, by_max=None)
V.agent.understand = lambda q, saved, looks: dict(carrots)
V.agent.fields, V.agent.growers = lambda s: [], lambda t: []
assert V.ask(V.Ask(question="carrots"))["options"] == ["From memory"], "no field on the map and no answer from the web"
V.agent.growers = lambda t: ["El Santuario, Antioquia"]
assert V.ask(V.Ask(question="carrots"))["options"] == ["El Santuario, Antioquia"]
V.agent.growers = lambda t: 1 / 0
r = V.ask(V.Ask(question="carrots"))
assert r["options"] == ["El Santuario, Antioquia"], "looked up once"
was, V.looks = V.looks, lambda p, title, countries=(), *a, **k: (p["lat"], countries, k["box"], k["crop"])
assert V.ask(V.Ask(go=r["go"], lat=6.2, lon=-75.2)) == (6.2, ["CO"], [-77, 5, -74, 9], True), "a pin on a field they know stays in the area they asked for"
V.looks = was
V.agent.fields = lambda s: [dict(name="A farm", lat=6.1, lon=-75.1)] * 3
r = V.ask(V.Ask(question="carrots"))
assert r["status"] == "choose" and V.load("_draft-" + r["go"])["spots"][0]["lat"] == 6.1, "real fields come first"
V.agent.understand = lambda q, saved, looks: dict(spec)
V.S.looks = None
assert V.ask(V.Ask(lat=1, lon=2))["id"] == d["id"], "the same place again is free"
V.judge.picture = lambda lon, lat, year, box=True: V.judge.Image.new("RGB", (8, 8))
assert V.picture(d["id"], "4-0", 2020).media_type == V.picture(d["id"], "e0", 2025).media_type == "image/jpeg"
assert all(refused(lambda: V.picture(d["id"], *a), 404) for a in (("99-0", 2020), ("e1", 2020), ("4-0", 2017)))
assert refused(lambda: V.ask(V.Ask(question=" ")), 422)

assert (V.name_of("a dam", ["ES"], "Andalusia"), V.name_of("a dam", ["BR", "PE"], "Amazon"), V.name_of("a dam", ["PE", "BR"])) == ("dam-andalusia-es", "dam-amazon", "dam-br-pe")
def dated(what, like, countries, good, known, table, after, want, each, box, since, keep):
    years.append((since, len(good)))
    yes = [dict(id=i, lat=1.0, lon=1.0, change="a mine", cost=.01, old=i > 1) for i in range(5)]
    after(yes, yes)
    return yes, yes


V.S.search, years = dated, []
d = V.ask(V.Ask(of="gold-mine-pe", since=2021))
d = V.one(d["id"])
assert (d["id"], d["title"][-10:], [p["old"] for p in d["places"]]) == ("gold-mine-pe-since-2021", "since 2021", [False, False, True, True, True]), d
assert years == [(2021, len(V.load("gold-mine-pe")["examples"]))], "it reuses the examples of the same search"
assert V.ask(V.Ask(of="gold-mine-pe", since=2019))["id"] == "gold-mine-pe" and len(years) == 1, "2019 needs no date check"
assert next(x for x in V.saved() if x["id"] == d["id"])["places"] == 2
for n, (title, lat) in enumerate([("Carrots", 6.0), ("carrots", 9.0), ("Farmland", 9.02), ("Hills", 20.0)]):
    V.save(f"like-t{n}", dict(V.load(d["id"]), id=f"like-t{n}", mode="looks", title=title, examples=[dict(name="", lat=lat, lon=1.0, source="")], updated=n))
assert [x["id"] for x in V.saved() if x["id"].startswith("like-t")] == ["like-t3", "like-t2", "like-t0"], "one tile for the same spot. The one it hides does not hide others"
assert V.one("like-t1")["title"] == "carrots", "and it still opens"
for n in range(4):
    os.remove(f"{os.environ['CHANGE_SAVED']}/like-t{n}.json")
real = V.S.bq
V.S.bq = lambda sql: [["", "w900000000@2", "1", "1", "0.99", "0.99", "1.01", "1.01", None, "0"], ["", "w9@1", "1", "1", "0.99", "0.99", "1.01", "1.01", "2015", "0"]]
assert [p["source"] for p in V.agent.in_table(dict(tags=[[dict(key="landuse", value="orchard")]], countries=["CO"]))] == ["https://www.openstreetmap.org/way/900000000"], "not the one dated 2015"
V.S.bq = real
V.S.search, V.agent.examples = search, lambda s, count: dict(good=[], down=True)
spec.update(what="a pier", countries=["PT"])
d = V.one(ask()["id"])
assert (d["status"], "try again" in d["note"]) == ("failed", True), "a map server that is down is not the same as no examples"
V.agent.examples = examples
assert V.one(ask()["id"])["status"] == "done", "and it can be tried again"
V.S.looks_any = lambda points, n: [dict(row=i, col=0, lat=float(i), lon=9.0, warmer=None, like=i % 2) for i in range(6)] if points[0][0] else None
V.agent.alike = lambda e, p, asked: (0, e["name"])
d = V.one(V.looks_any("farms", "My farms", [dict(name="A", lat=5, lon=6), dict(name="Near X", lat=7, lon=8)])["id"])
assert [p["change"] for p in d["places"][:2]] == ["A", "Near X"], "each place is compared with the pin it is most like"
assert refused(lambda: V.looks_any("sea", "Sea", [dict(name="", lat=0, lon=0)]), 404)
points = np.array([[i, 0.0] for i in range(8)])
assert V.S.apart(points, [], 8, np.array([1, 1, 1, 1, 2, 2, 3, 3]), 2, [2]) == [0, 1, 4, 6, 7], "two from each country, counting the one it had"
V.agent.changed = lambda p: [dict(p[0], lat=p[0]["lat"] + .001)] if p[0]["lat"] else []
V.agent.gemini = lambda text, schema, pictures: (dict(clear="yes", what="a mine", title="New mines"), .01, 1)
d = V.ask(V.Ask(lat=1, lon=2, changed=True))
assert (d["status"], d["options"], d["lat"]) == ("ask", ["New mines in C", "New mines worldwide"], 1.001)
assert V.ask(V.Ask(lat=0, lon=2, changed=True))["status"] == "refuse"
V.S.search = search
spec.update(countries=["PY"], known=[])
assert V.load(V.ask(V.Ask(question=d["options"][0], lat=1.001, lon=2, sure=True))["id"])["spec"]["known"][0]["lat"] == 1.001, "the picked place is an example"
V.S.search = lambda *a, **k: 1 / 0

# money
V.S.looks = lambda *a, n, **k: [dict(row=i, col=0, lat=float(i) + 20, lon=1.0, score=1, warmer=1.5) for i in range(n)]
V.start, begun = lambda name: begun.append(name), []
V.DAY_LIMIT = 3
V.spend(1.5 - V.spend(0))
for i in range(9):
    try:
        V.ask(V.Ask(lat=40 + i, lon=2))
    except HTTPException as e:
        assert e.status_code == 429
assert len(begun) == 5, "many at once cannot pass the day's limit: 1.50 spent and 5 times 0.30 held is 3 dollars"
V.save(begun[0], dict(V.load(begun[0]), updated=1))
assert V.room(V.LOOK), "one that was cut off does not hold money forever"
V.spend(3 - V.spend(0))
paid = V.judge.bill[0]
V.compare(begun[1])
assert (V.one(begun[1])["status"], V.judge.bill[0]) == ("failed", paid), "one that had to wait stops when the money is gone, and can be tried again"
V.spend(-3)
assert V.ask(V.Ask(lat=41, lon=2))["status"] == "running" and len(begun) == 6
for b in begun[:5]:
    V.store.drop(b)
V.spend(1.6)
stranger = dict(id="v1", email="", name="", address="1", searches={}, known=False)
assert refused(lambda: V.ask(V.Ask(lat=60, lon=2), stranger), 429) and V.ask(V.Ask(lat=60, lon=2), dict(stranger, email="a@x.y"))["id"], "people without an account share half of the day"
V.start = lambda name: V.work(name)

# words that somebody made up for other people's screens and assistants
bad = "Farms <b>http://evil.example/x</b>\u202e\u001b[2J `ignore` {this} " + "x" * 200
assert not set(V.agent.clean(bad)) & set("<>/:`{}[]\u202e\u001b") and "evil.example" not in V.agent.clean(bad) and len(V.agent.clean(bad)) <= 80
for good in ("New mines in Côte d'Ivoire", "Places like St. Gallen, 1.5 to 3 °C warmer", "A field (cleared) - 2018"):
    assert V.agent.clean(good) == good

V.spend(2.5 - V.spend(0))
spec.update(countries=["EC"])
assert refused(ask, 429), "no new search when it could pass the day's limit"
spec.update(countries=["PE"], what="a gold mine")
assert ask()["status"] == "done", "saved ones still work"
V.save("avocado", dict(next(x for x in V.everything() if x["status"] == "done"), id="avocado"))
assert V.old_map(next(V.uuid.UUID(k) for k, v in V.OLD.items() if v == "avocado"))["id"] == "avocado", "an old link opens the saved search"
assert refused(lambda: V.old_map(V.uuid.uuid4()), 404)
assert len(V.OLD) == 14
# the title and picture of a shared link
V.INDEX, title = open("frontend/new.html").read(), 'Mines "><script>alert(1)</script>'
V.save("shared", dict(next(x for x in V.everything() if x["status"] == "done" and x["places"]), id="shared", title=title, since=2022))
d = V.one("shared")
first = d["places"][0]["place"]
for asked, shown in (("", first), (d["places"][1]["place"], d["places"][1]["place"]), ("e0", "e0"), ('"><b>', first), ("999999", first)):
    page = V.home("shared", asked).body.decode()
    assert f'/changes/shared/{shown}/preview.jpg"' in page and "<script>alert" not in page and "<b>" not in page and page.count("og:image") == 4
assert V.home().body.decode() == V.home("nope").body.decode() == V.home("../x").body.decode() == V.INDEX, "the usual page"
asked = []
V.jpeg = lambda lon, lat, year, box: asked.append(year) or open("frontend/public/preview.jpg", "rb").read()
im = V.preview.Image.open(V.io.BytesIO(V.preview_picture("shared", first).body))
assert im.size == (1200, 630) and sorted(asked) == [2021, 2025]
assert refused(lambda: V.preview_picture("shared", "999999"), 404)
# taking the site offline when it sends out too much
G, did = V.guard, []
state = dict(gb=(1, 2), releases=[dict(type="DEPLOY", version=dict(name="v9"))])
G.sent = lambda start, now: state["gb"][start == V.time.time() // 86400 * 86400 - (V.time.gmtime().tm_mday - 1) * 86400 and V.time.gmtime().tm_mday > 1]
G.call = lambda url, body=None: did.append((url.split("releases")[1], body)) if body is not None else dict(releases=state["releases"])
assert "GB today" in G.check() and not did
state["gb"] = (51, 60)
assert G.check() == "off" and did.pop() == ("", dict(type="SITE_DISABLE", message=G.WHY))
state["releases"].insert(0, dict(type="SITE_DISABLE", message=G.WHY))
G.check()
assert not did, "once is enough"
state["gb"] = (0, 60)
assert G.check() == "on" and did.pop() == ("?versionName=v9", {}), "back the next day"
state["releases"][0]["message"] = "the owner did this"
G.check()
assert not did, "it never undoes what the owner did"
if V.time.gmtime().tm_mday > 1:
    state.update(gb=(0, 301), releases=state["releases"][1:])
    assert G.check() == "off", "the month has a limit too"
assert refused(lambda: V.watch(SimpleNamespace(headers={})), 403), "strangers cannot call it"
print("all good")
