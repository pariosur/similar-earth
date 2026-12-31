"""The change search as a web service. Run it from the repo root:

    CHANGE_TABLE=change.south_america poc/change-search/.venv/bin/uvicorn --app-dir change service:app --port 8090

POST /changes {"question": "..."}      a saved search, a question back, or a new search that has started
POST /changes {"lat": 1, "lon": 2}     places that look like this one
POST /changes {"of": "ID", "since": 2021}  a saved change search again, only what is new since that year
POST /changes {..., "changed": true}   says what changed there, and asks where to look for more. Send the answer back with that lat and lon
GET  /changes                          finished searches, for the home page
GET  /changes/ID                       the step it is at and the places so far
GET  /old/UUID                         one of the 14 maps of the first version of the app, as a search
GET  /near?lat=1&lon=2, /find?q=Cusco  the town at a point, and the point of a town
GET, POST, DELETE /me                  their searches and how many are left, sign in, and sign out. DELETE /me?forget=true deletes the account
POST /changes/ID/more                  up to 20 places instead of 10
POST /changes/ID/flag {"place": "..."} "this is not one"
POST /guard                            for Cloud Scheduler: goes offline when it sends out too much data. See guard.py
POST /mcp                              the same saved searches, for AI assistants. See connector.py. Signing in for them is in apps.py
GET, POST /allow/ID                    what an app that wants to connect is called, and yes or no
GET  /changes/ID/PLACE/preview.jpg     what apps show for a link to it. See preview.py
GET  /changes/ID/PLACE/2018.jpg        a picture of one of its places, any year from 2018 to 2025. e0 is its first example, e1 the next

ponytail: one process, searches saved as files in SAVED, work done in threads. On Cloud Run, load(), save() and the pictures
move to Firestore and Cloud Storage, and start() makes a Cloud Task. Behind a proxy, uvicorn must be told to trust its
address header, or every visitor counts as one address.

One new search is free, then people sign in with Google. See people.py. Set CHANGE_GOOGLE_CLIENT to the client id.
"""
import base64
import functools
import hashlib
import io
import json
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import search as S  # first, so that search is the one in this folder
import agent
import apps
import connector
import featured
import guard
import judge
import names
import people
import preview
import store
from store import SAVED, everything, load, lock, running, save  # noqa: F401

TABLE = os.environ.get("CHANGE_TABLE", "change.world")
DAY_LIMIT = float(os.environ.get("CHANGE_DAY_LIMIT", 5))  # dollars
LOOK = 0.30  # and for a "looks like"
HOLD = 0.65  # kept free for each running search, the most one should cost
ENOUGH = 5  # with fewer examples than this, borrow from saved searches for the same thing elsewhere
FIRST, MOST = 10, S.SHOWN  # places shown at first, and after asking for more
TRIES = 2  # a search that breaks is run once more by itself
LEFT = 120, 70, 45, 20  # seconds: a whole search, and at least this much left in each step. From about ten runs
DATED = 2019  # the first pictures are from the summer of 2018, so "since 2019" needs no date check
EACH = 3  # places from one country when the area is big, or a worldwide search shows only India
HOME = ["cleared-field-or-pasture-that-was-dense-rainforest-in-2018-amazon", "barren-or-shrubby-burn-scar-that-was-dense-forest-in-2018-california-us",
        "newly-flooded-reservoir-behind-a-dam-tr", "gold-mine-pe", "lithium-evaporation-pond-that-was-natural-salt-flat-in-2018-puna-de-atacama-ar",
        "solar-farm-andalusia-es-since-2023", "solar-farm-world", "greenhouse-ma",
        "like-finney-county-kansas-6a831213", "glaciers", "like-glen-coe-scottish-highlands-5f770373", "volcanic-terrain",
        "like-chianti-hills-near-greve-tuscany-ae9da89b", "sugarcane", "like-deadvlei-surrounding-dunes-1fef147e", "avocado"]
# The home page, in this order. Picked by eye. The other featured maps still open from old links, but their pins are often beside the thing they name.
COVERS = {HOME[0]: "134171725922999"}  # the place shown on the home page, when the first one is not the clearest
FLAGS = 2  # different signed-in people before a place is hidden. Never on the home page searches, which we picked ourselves
judge.MAX_DOLLARS = float("inf")  # that cap is per process. Here a search makes at most 120 checks and the day has a limit
POOL, BATCH, SLOW = 36, 12, 25  # "looks like": places to compare with the example at most, at once, and seconds to wait for them
jobs = ThreadPoolExecutor(2)
quick = ThreadPoolExecutor(4)  # "looks like" takes seconds, so it must not wait behind two long searches


ME = uuid.uuid4().hex[:8]


def spend(dollars):
    """Everything spent today. Each running copy adds to a file of its own, so two that save at the same time cannot lose each other's dollars."""
    with lock:
        day = f"_spent_{time.strftime('%Y-%m-%d', time.gmtime())}"
        if dollars:
            save(f"{day}_{ME}", {"dollars": (load(f"{day}_{ME}") or {"dollars": 0})["dollars"] + dollars})
        total = sum((load(f[:-5]) or {"dollars": 0})["dollars"] for f in store.files() if f.startswith(day))
        for part in (.5, .8):
            if total - dollars < DAY_LIMIT * part <= total:
                print(f"ALERT {part:.0%} of today's {DAY_LIMIT:g} dollars for searches is used", flush=True)  # limits.py sends lines like this by email
        return total


def settle():
    """Adds what pictures and BigQuery have cost since the last call. Answers that were already saved cost nothing."""
    with lock:
        now = judge.bill[0] + S.billed[0] / 2 ** 40 * 6.25
        settle.last, new = now, now - settle.last
        return spend(new)


settle.last = 0.0


def room(hold=HOLD, who=None):
    """Is there money left today for one more search, counting the ones still running?
    People without an account share half of the day, so nobody can use it all up by pretending to be many."""
    taken = sum(LOOK if d.get("mode") == "looks" else HOLD for d in everything() if running(d))
    return spend(0) + taken + hold <= DAY_LIMIT * (.5 if who and not who["email"] else 1)


def need_room(hold, who=None):
    if not room(hold):
        raise HTTPException(429, "Today's limit for new searches is reached. Saved searches still work.")
    if not room(hold, who):
        raise HTTPException(429, "Please sign in to search for something new today. Saved searches still work.")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def name_of(what, countries, region=""):
    """The same thing in the same area always gets the same id, so nobody pays for it twice."""
    codes = sorted(c.lower() for c in countries)
    area = "-".join([slug(region), *codes[:len(codes) == 1]] if slug(region) else codes) or "world"
    if len(area) > 30:
        area = hashlib.md5(area.encode()).hexdigest()[:10]
    return slug(re.sub(r"^(an?|the) ", "", what.lower()))[:60] + "-" + area


def used(d):
    """The examples nobody took out. They keep their numbers, because browsers remember the picture of "e0"."""
    return [e for e in d["examples"] if not e.get("out")]


def fresh(d):
    """The places that are not marked as older than the start year."""
    return [p for p in d["places"] if not p.get("old")]


def public(d):
    """What a visitor may see. Never the question as it was typed, or who asked."""
    out = {k: d[k] for k in ("id", "status", "step", "title", "what", "countries", "since", "note", "updated")} | dict(titles=d.get("titles", {}))
    out["mode"] = d.get("mode", "changed")
    if d["status"] == "running" and d.get("started"):
        out["seconds"] = round(time.time() - d["started"])
        out["left"] = max(LEFT[0] - out["seconds"], LEFT[1 if not d["examples"] else 2 if not d["step"].startswith("Checked") else 3])
    # the search skips the places it learned from, so they are shown apart from the ones it found. "e0" is what picture() calls them
    state = {n for _, n in names.named((d.get("spec") or {}).get("region", ""), d["countries"])}  # searches from before December 30, 2026 can hold places over the border
    out["examples"] = [dict(near := names.near(e["lat"], e["lon"], tuple(d["countries"])), place=f"e{i}", name=e["name"] or near["name"],
                            lat=e["lat"], lon=e["lon"], source=e["source"]) for i, e in enumerate(d["examples"]) if not e.get("out")]
    if out["mode"] == "changed" and state:
        out["examples"] = [e for e in out["examples"] if e["region"] in state]
    places = [dict({k: p.get(k) for k in ("place", "lat", "lon", "change", "warmer", "old", "like")}, **names.near(p["lat"], p["lon"], tuple(d["countries"])))
              for p in d["places"] if d["id"] in HOME or sum(x[0] != "v" for x in d["flags"].get(p["place"], [])) < FLAGS]
    places = [p for p in places if not state or p["region"] in state]
    new = [p for p in places if not p["old"]]
    out["places"] = new[:d["want"]] + [p for p in places if p["old"]]
    out["more"] = d["status"] == "done" and d["want"] < MOST and len(new) >= FIRST  # fewer than 10 means it already looked everywhere it could
    return out


def borrowed(d):
    have = {(e["lat"], e["lon"]) for e in d["examples"]}
    return list({(e["lat"], e["lon"]): e for o in everything() if o["what"] == d["what"] and o["status"] == "done"
                 for e in used(o) if (e["lat"], e["lon"]) not in have}.values())


def work(name):
    """Runs one search. Safe to run again after a crash: picture answers are kept, so they are not paid for twice."""
    d = load(name)
    d["tries"] = d.get("tries", 0) + 1

    def step(text, **more):
        with lock:
            d.update(more, flags=load(name)["flags"], step=text, updated=time.time())
            save(name, d)

    def shown(yes):
        return [dict(place=str(c["id"]), lat=c["lat"], lon=c["lon"], change=c["change"], old=c.get("old", False)) for c in yes]
    if d["tries"] > TRIES + 2:  # it keeps taking the service down with it, so do not start it again after every restart
        return step("Failed", status="failed", note="Something went wrong. Please try again.")
    try:
        if not d["examples"]:
            step("Looking for real examples")
            r = agent.examples(d["spec"], count=lambda n, of: step(f"Checking {of} likely examples, {n} confirmed"))
            settle()
            if r.get("down") and not r["good"] and not borrowed(d):
                return step("Failed", status="failed", note="The map service we use to find examples is not answering. Please try again in a few minutes.")
            step("Found examples", examples=[dict(name=e["name"], lat=e["lat"], lon=e["lon"], source=e["source"],
                                                  vector=((e["vector"][1] - e["vector"][0]) / S.STEP).round(2).tolist()) for e in r["good"]])
            if d.get("ask") and d["examples"]:  # stop here until they say that these are right, see agreed()
                return step("Are these right?", status="check")
        use = used(d)
        if len(use) < ENOUGH:
            use = use + borrowed(d)
            step(d["step"], note="Few examples were found in this area, so these results are less certain.")
        if not use:
            return step("No examples found", status="none", note="No real examples were found to search with. Try another area or wording.")
        step("Searching for similar changes")

        def after(yes, checks):
            settle()
            step(f"Checked {len(checks)} places", places=shown(yes))
        wide = not d["countries"] or len(d["countries"]) > 60  # reading the whole table would cost 63 cents a round
        box = d["spec"].get("box") or ()
        yes, _ = S.search(d["what"], d["spec"]["lookalikes"], d["countries"], [np.array(e["vector"]) for e in use],
                          [(e["lon"], e["lat"]) for e in used(d)], table=TABLE + "_small" * wide, after=after, want=d["want"],
                          each=EACH if not box and (not d["countries"] or len(d["countries"]) >= 8) else None, box=box,
                          since=d["since"] if d["since"] > DATED else 0, keep=lambda p: names.within(p, d["spec"].get("region", ""), d["countries"]))
        step("Done", status="done", **({} if fresh(d) or not d["places"] else dict(note=f"Everything we found looks older than {d['since']}.")))
    except Exception as e:
        print("search", name, "failed:", repr(e)[:500], flush=True)
        if d["tries"] < TRIES:
            step("Something broke, trying again", error=repr(e)[:500])
            return work(name)
        if d["want"] > FIRST and len(fresh(d)) >= FIRST:  # asking for more must not lose the ones already there
            step("Done", status="done", want=FIRST, note="Could not look for more just now. Please try again.")
        else:
            step("Failed", status="failed", error=repr(e)[:500], note="Something went wrong. Please try again.")
    finally:
        settle()


MIXED = "Different crops can look the same from above, so some of these may grow something else."


def compare(name):
    """For "looks like": Gemini compares each place with the example. It says what they share, or leaves the place out if it is different."""
    d = load(name)
    looked = len(d["pool"])
    try:
        while len(d["places"]) < d["want"] and d["pool"] and spend(0) < DAY_LIMIT:
            batch, d["pool"] = d["pool"][:BATCH], d["pool"][BATCH:]  # may find a few too many, which "Show more" uses
            before, fit = d["places"], {}
            ex = ThreadPoolExecutor(len(batch))
            says = {ex.submit(agent.alike, d["examples"][p.get("like", 0)], p, d["title"]): i for i, p in enumerate(batch)}

            def show():
                settle()
                kept = sorted((f, i) for i, (f, _) in fit.items() if f < 2)  # the closest first
                with lock:
                    d.update(places=before + [dict(batch[i], change=fit[i][1]) for _, i in kept], flags=load(name)["flags"], updated=time.time())
                    save(name, d)
            for job in agent.done_by(says, SLOW):
                try:
                    fit[says[job]] = job.result()
                except Exception as e:  # no picture or no answer: show it last, without a reason
                    print("compare", name, "failed:", repr(e)[:200], flush=True)
                    fit[says[job]] = 1.5, ""
                show()
            ex.shutdown(wait=False, cancel_futures=True)
            fit.update({i: (1.5, "") for i in range(len(batch)) if i not in fit})
            show()
    finally:
        with lock:
            d.update(status="done" if d["places"] else "failed" if d["pool"] else "none", step="Done", flags=load(name)["flags"], updated=time.time(),
                     note=(MIXED if d.get("crop") else "") if d["places"] else "We could not finish this one. Please try again later." if d["pool"] else "Nowhere fits all of that. Try fewer limits." if not looked else
                     f"We compared the {looked} closest places in pictures, and none of them shows it. Narrow things, such as most waterfalls, are hard to find this way. Try the landscape around it.")
            save(name, d)


QUEUE = os.environ.get("CHANGE_QUEUE", "")  # projects/P/locations/L/queues/Q
URL, ROBOT = os.environ.get("CHANGE_URL", ""), os.environ.get("CHANGE_ROBOT", "")  # the address where searches run, and the account the queue calls it with


def start(name):
    """On Cloud Run a search must run inside a request, or it is slowed to a stop. So Cloud Tasks makes that request, and makes it again if we go down."""
    if QUEUE:
        return judge.fetch(f"https://cloudtasks.googleapis.com/v2/{QUEUE}/tasks",
                           {"task": {"dispatchDeadline": "1800s", "httpRequest": {"url": f"{URL}/run/{name}", "httpMethod": "POST",
                                                                                 "oidcToken": {"serviceAccountEmail": ROBOT, "audience": URL}}}},
                           {"Authorization": "Bearer " + judge.token("gcp")})
    if load(name).get("mode") == "looks":
        return quick.submit(compare, name)
    return jobs.submit(work, name)


@asynccontextmanager
async def begin(_):
    for d in everything():  # searches cut off by a restart
        if d["status"] == "running" and not QUEUE:
            start(d["id"])
    names.towns()  # before anybody is let in, or the first visitors each make it read all the names at once, and wait 10 seconds
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Similar Earth change search", lifespan=begin, docs_url=None, redoc_url=None, openapi_url=None)
PAGE = os.environ.get("CHANGE_PAGE", "")
# the page may only run its own code and Google's sign in, and nobody may put it inside another site
INDEX = open(PAGE + "/index.html").read() if PAGE else ""
INLINE = [base64.b64encode(hashlib.sha256(x.encode()).digest()).decode() for x in re.findall(r"<script>(.*?)</script>", INDEX, re.S)]
HEADERS = {
    "Content-Security-Policy": "; ".join((
        "default-src 'self'", "script-src 'self' https://accounts.google.com/gsi/client https://static.cloudflareinsights.com/beacon.min.js" + "".join(f" 'sha256-{h}'" for h in INLINE),
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com/gsi/style", "font-src https://fonts.gstatic.com",
        "img-src 'self' data: blob: https://server.arcgisonline.com", "connect-src 'self' https://server.arcgisonline.com https://accounts.google.com/gsi/ https://cloudflareinsights.com",
        "frame-src https://accounts.google.com/gsi/", "worker-src 'self' blob:", "object-src 'none'", "base-uri 'none'", "form-action 'self'", "frame-ancestors 'none'")),
    "Strict-Transport-Security": "max-age=31536000", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin", "Cross-Origin-Opener-Policy": "same-origin-allow-popups"}


@app.middleware("http")
async def protect(request, call_next):
    response = await call_next(request)
    response.headers.update(HEADERS)
    if request.url.path.startswith("/assets/"):  # a new version has new names
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable" if response.status_code == 200 else "no-store")
    elif "text/html" in response.headers.get("content-type", ""):  # so everybody gets a new version at once
        response.headers["Cache-Control"] = "no-cache"
    return response


app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)


def only_robot(request):
    try:
        g = people.google(request.headers.get("authorization", "").removeprefix("Bearer "), URL)
        assert URL and ROBOT and g["email"] == ROBOT and g["email_verified"]
    except Exception:
        raise HTTPException(403, "Not for you.")


@app.post("/guard")
def watch(request: Request):
    """Only for Cloud Scheduler, every 10 minutes. See guard.py."""
    only_robot(request)
    return dict(done=guard.check())


@app.post("/run/{name}")
def run(name: str, request: Request):
    """Only for Cloud Tasks. Stays open until the search is done."""
    only_robot(request)
    store.kept.pop(name, None)  # the copy that shows the pages may have changed it since we last ran it
    d = find(name)
    if d["status"] == "running":  # the queue may send the same one twice
        (compare if d.get("mode") == "looks" else work)(name)
    return dict(ok=True)


# What the agent does not write: the question after a pin on the map, where there is no question of theirs to take the language from, and parts of titles.
# One line for each language in frontend/src/next/locales
FOUND = dict(en=("This looks like {}. Where should we look for more?", "{} in {}", "{} worldwide", " since {}", "Places like {}"),
             es=("Esto parece {}. ¿Dónde buscamos más?", "{} en {}", "{} en todo el mundo", " desde {}", "Lugares como {}"),
             pt=("Isto parece {}. Onde vamos procurar mais?", "{} em {}", "{} no mundo todo", " desde {}", "Lugares como {}"))


class Ask(BaseModel):
    question: str = Field("", max_length=500)
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    changed: bool = False
    looks: bool | None = None  # which of the two they picked on the home page. Only a hint
    of: str = Field("", max_length=130)  # a saved change search, to see it from a later year
    sure: bool = False  # start at once, without showing first what we understood
    go: str = Field("", max_length=130)  # yes to what we understood
    spot: int = Field(0, ge=0, le=3)  # and which of the places we showed
    agree: bool = False  # yes to the examples of a change search
    leave_out: list[str] = Field([], max_length=5)  # except these, such as "e0"
    session: str = Field("", max_length=32)  # made by the page for each visit, so what somebody asks one after the other stays together
    since: int = Field(agent.BEFORE, ge=agent.BEFORE, le=agent.AFTER)
    language: str = Field("en", max_length=2)  # of the page. See FOUND


class Flag(BaseModel):
    place: str = Field(max_length=30)


def looks(p, title, countries=(), without=(), climate="any", min_c=None, max_c=None, by_min=None, by_max=None, who=None, titles=None, box=(), crop=False):
    """Saved like the others, so it has an address and the same question is free the next time."""
    by_min = 1 if by_min is None else by_min  # a tenth of a degree is not "warmer"
    key = json.dumps([round(p["lat"], 3), round(p["lon"], 3), sorted(countries), sorted(without), climate, min_c, max_c, by_min, by_max] + [list(box), crop] * bool(box or crop))
    name = "like-" + (re.sub(r"[^a-z0-9]+", "-", p["name"].lower()).strip("-")[:40] + "-" + hashlib.md5(key.encode()).hexdigest()[:8]).strip("-")
    ready = lambda: (d := load(name)) and (d["status"] in ("done", "none") or running(d))  # noqa: E731

    def no():  # a new one counts like a search for a change
        need_room(LOOK, who)
        if who and (said := people.stop(who)):
            go = "like-" + hashlib.md5(name.encode()).hexdigest()[:16]  # so it can start as soon as they are signed in
            save(f"_draft-{go}", dict(mode="looks", seen=True, spots=[p], title=title, titles=titles or {}, countries=list(countries), without=list(without), climate=climate, min_c=min_c, max_c=max_c, by_min=by_min, by_max=by_max, box=list(box), crop=crop))
            return dict(said, go=go)
    with lock:
        if ready():
            return public(load(name))
        if said := no():
            return said
    r = S.looks(p["lat"], p["lon"], countries, without, climate, min_c, max_c, n=2 * POOL, by_min=by_min, by_max=by_max, **(dict(box=box) if box else {}))
    settle()
    if r is None:
        return dict(status="ask", message="That point is in open water. Which place on land did you mean?", options=[])
    home = names.near(p["lat"], p["lon"])
    pool = [dict(place=f"{c['row']}-{c['col']}", lat=c["lat"], lon=c["lon"], change="", warmer=c["warmer"]) for c in r]
    if home["region"] and not crop:  # more of Tuscany is not an answer to "like Tuscany"
        pool = [c for c in pool if (n := names.near(c["lat"], c["lon"]))["region"] != home["region"] or n["country"] != home["country"]]
    with lock:
        if ready():  # asked twice at the same moment
            return public(load(name))
        if said := no():
            return said
        save(name, dict(id=name, mode="looks", status="running", step="Comparing pictures", title=title, titles=titles or {}, what="", countries=list(countries),
                        since=agent.BEFORE, note="", examples=[dict(name=p["name"], lat=p["lat"], lon=p["lon"], source="")], places=[],
                        pool=pool[:POOL], want=FIRST, flags={}, crop=crop, updated=time.time()))
        if who:
            people.remember(who, name, new=True)
    start(name)
    return public(load(name))


def looks_any(name, title, pins):
    """Places like any of several examples. For the featured maps and the maps people made in the first version of the app."""
    with lock:
        if load(name):
            return public(load(name))
    pins = pins[:24]
    r = S.looks_any([(p["lat"], p["lon"]) for p in pins], POOL)
    settle()
    if r is None:
        raise HTTPException(404, "None of these pins are on land.")
    with lock:
        if not load(name):
            save(name, dict(id=name, mode="looks", status="running", step="Comparing pictures", title=title, what="", countries=[], since=agent.BEFORE,
                            note="", examples=[dict(name=p["name"], lat=p["lat"], lon=p["lon"], source="") for p in pins], places=[],
                            pool=[dict(place=f"{c['row']}-{c['col']}", lat=c["lat"], lon=c["lon"], change="", warmer=None, like=c["like"]) for c in r],
                            want=FIRST, flags={}, updated=time.time()))
            start(name)
    return public(load(name))


# links to the maps of the first version of the app. All were our own, and each is a saved search now
OLD = {
    "6595b796-2a86-55fe-8046-c6504af8a7ce": "avocado",
    "b59b1774-92f6-5bf7-ac59-2c08f90c6ab0": "cacao",
    "e15be847-395a-53a7-ac24-05556be81815": "coffee",
    "83247daf-70b1-5dc3-ada3-ae94802857f2": "desert-regions",
    "40cc865b-ae44-50f2-9979-069c19d83bdf": "glaciers",
    "8991ae21-653a-5423-a40b-7add915aadc0": "macadamia",
    "f1aa058d-e274-59af-986c-ef4a5d9448f9": "mangroves",
    "d7a24c69-92ae-5a52-baf8-9ebf2679f82d": "solar-farms",
    "86208fbb-e832-5a17-a4a5-8d608daeac1e": "sugarcane",
    "c57fb695-19b5-5470-bb76-d324fdcd1812": "tropical-beaches",
    "c9779a70-806e-55d3-83cc-235255e00bd3": "tropical-dry-forest",
    "9369da68-f227-57fa-b7ef-ab88300872db": "volcanic-terrain",
    "45d391ed-0047-5d54-986d-fae6deffeeb2": "wildfire-zones",
    "81f4075f-9786-58db-9229-82b8a2aff29f": "wine-grapes",
}


@app.get("/old/{map_id}")
def old_map(map_id: uuid.UUID):
    return public(find(OLD.get(str(map_id), "-")))


def begin_search(spec, sure=True, who=None):
    """Shows the saved search for this change, area and start year, or starts it. If not sure, it first says what it would look for.
    who: the person, so that their limits count."""
    spec["since"] = spec["since"] if spec["since"] > DATED else agent.BEFORE
    base = name_of(spec["what"], spec["countries"], spec.get("region", ""))
    late = spec["since"] > DATED
    name = base + f"-since-{spec['since']}" * late
    with lock:
        d = load(name)
        if d and (d["status"] in ("done", "check") or running(d)):
            return public(d)
        if not room():
            raise HTTPException(429, "Today's limit for new searches is reached. Saved searches still work.")
        if not sure:
            save(f"_draft-{name}", spec)
            title, what = spec.get("said_title") or spec["title"], spec.get("said_what") or spec["what"]
            return dict(status="confirm", mode="changed", go=name, title=title + (f" ({spec['since']}+)" if spec.get("said_title") else f" since {spec['since']}") * late, message=what[:1].upper() + what[1:], options=spec["narrower"][:3])
        if who and (no := people.stop(who) or not room(who=who) and dict(status="signin", message="Sign in to run this one. The free searches of today are used up.", options=[])):
            save(f"_draft-{name}", spec)  # so it can start as soon as they are signed in
            return dict(no, go=name)
        # the same search from another year has the same examples, and its picture checks are already paid for
        twin = next((o["examples"] for o in everything() if o["id"].split("-since-")[0] == base and o["examples"]), [])
        d = dict(id=name, status="running", step="Starting", title=spec["title"] + f" since {spec['since']}" * late, what=spec["what"],
                 titles={k: x + FOUND[k][3].format(spec["since"]) * late for k, x in spec.get("titles", {}).items()},
                 countries=spec["countries"], since=spec["since"], note="", spec=spec, ask=True, examples=twin, places=[], want=FIRST, flags={}, started=time.time(), updated=time.time())
        save(name, d)
        if who:
            people.remember(who, name, new=True)
    start(name)
    return public(d)


def agreed(d, out, who):
    """They saw the examples of a change search and said yes. out: the ones that are not what they meant."""
    with lock:
        d = load(d["id"])
        if d["status"] != "check":  # somebody was faster
            return public(d)
        if len({e for e in out if re.fullmatch(r"e\d", e) and int(e[1:]) < len(d["examples"])}) == len(d["examples"]):
            return dict(status="ask", message="Then we have nothing to compare with. Can you describe it in other words?", options=[])
        if who and (no := people.stop(who, agreed=True) or not room(who=who) and dict(status="signin", message="Sign in to run this one. The free searches of today are used up.", options=[])):
            return dict(no, go=d["id"])
        if not room():
            raise HTTPException(429, "Today's limit for new searches is reached. Saved searches still work.")
        for i, e in enumerate(d["examples"]):
            e["out"] = f"e{i}" in out
        d.update(status="running", step="Searching for similar changes", started=time.time() - (LEFT[0] - LEFT[1]), updated=time.time(), tries=0)
        save(d["id"], d)
        if who:
            people.remember(who, d["id"], new=not any(day and x["id"] == d["id"] for x, day in people.mine(who)))
    start(d["id"])
    return public(d)


@app.post("/changes")
def asked(q: Ask, request: Request, response: Response):
    who = people.who(request)
    out = answer(q, who)
    if "id" in out and not who["known"] and load("_person-" + who["id"]):  # their first new search, so now they get a cookie
        people.session(who["id"], request, response)
    return out


def answer(q, who):
    """Every question goes through here, from the page and from connected apps, so the limits are the same."""
    if people.too_many(who):
        raise HTTPException(429, "That is a lot of questions for one day. Please come back tomorrow. Saved searches still work.")
    try:
        out = ask(q, who)
    except HTTPException as e:
        apps.talked(q, who, dict(status="error", message=e.detail))
        raise
    apps.talked(q, who, out)
    if "id" in out and who["known"]:
        people.remember(who, out["id"])
    return out


def pinned(q):
    """The place under a pin, a title for places like it, and that title in the other languages."""
    near = names.near(q.lat, q.lon)["name"]
    return (dict(name=near, lat=q.lat, lon=q.lon), f"Places like the land {near[0].lower() + near[1:]}" if near.startswith("Near ") else f"Places like {near}",
            {} if near.startswith("Near ") else {k: x[4].format(near) for k, x in FOUND.items() if k != "en"})  # the page has "Near" itself


def ask(q, who=None):
    if spend(0) >= DAY_LIMIT * .5:
        need_room(.01, who)  # reading a question costs about a cent
    if q.agree and re.fullmatch(r"[a-z0-9-]+", q.go) and (d := load(q.go)) and (d["status"] in ("check", "done") or running(d)):
        return agreed(d, q.leave_out, who)
    if q.go:
        spec = load(f"_draft-{q.go}") if re.fullmatch(r"[a-z0-9-]+", q.go) else None
        if not spec:
            raise HTTPException(404, "Please type your search again.")
        if spec.get("mode") == "looks":
            if not spec["spots"]:
                raise HTTPException(404, "Please type your search again.")
            if spec.get("crop") and q.lat is not None and q.lon is not None:  # a field they know, instead of the towns we named
                p, title, titles = pinned(q)
                return looks(p, title, spec["countries"], who=who, titles=titles, box=spec["box"], crop=True)
            return looks(spec["spots"][min(q.spot, len(spec["spots"]) - 1)], *(spec[k] for k in ("title", "countries", "without", "climate", "min_c", "max_c", "by_min", "by_max")), who, spec.get("titles"), spec.get("box") or (), spec.get("crop", False))
        return begin_search(spec, who=who)
    if q.of:
        d = find(q.of)
        if d.get("mode") == "looks":
            raise HTTPException(422, "Only changes have a start year.")
        return begin_search(dict(d["spec"], since=q.since), who=who)
    question, point = q.question.strip(), q.lat is not None and q.lon is not None
    if point and q.changed:
        language = q.language if q.language in FOUND else "en"
        new = agent.whats_new(q.lat, q.lon, language)
        settle()
        if not new:
            return dict(status="refuse", message="We see no clear change here between 2018 and 2025. Try a spot where something new appeared.", options=[])
        country = names.near(new["lat"], new["lon"])["country"]
        message, here, anywhere, *_ = FOUND[language]
        return dict(status="ask", message=message.format(new["what"]), options=[here.format(new["title"], country), anywhere.format(new["title"])], lat=new["lat"], lon=new["lon"])
    if point and not question:
        p, title, titles = pinned(q)
        return looks(p, title, who=who, titles=titles)
    if len(question) < 3:
        raise HTTPException(422, "Please describe a place or a change.")
    try:
        spec = agent.understand(question, {d["what"] for d in everything() if d["what"] and d["status"] in ("running", "done")}, q.looks)
    except Exception as e:
        print("understand failed:", repr(e)[:300], flush=True)
        raise HTTPException(503, "This is taking too long right now. Please try again.")
    spend(spec["cost"])
    if spec["decision"] != "search":
        side = dict(mode=spec["mode"]) if spec["decision"] == "ask" else {}  # so the page can turn to the side they meant
        return dict(status=spec["decision"], message=spec["message"], options=spec["options"], **side)
    if spec["mode"] == "changed" and not (spec["countries"] or spec.get("region") or spec.get("worldwide") or point):  # the agent should have asked
        return dict(status="ask", mode="changed", message="Where should we look?", options=[*spec["narrower"][:3], "Anywhere in the world"])
    if spec["mode"] == "looks":
        if not spec["place"]:
            return dict(status="ask", mode="looks", message="Which place should the results look like?", options=[])
        how = spec["climate"]
        if how != "any" and all(spec[k] is None for k in ("by_min", "by_max", "min_c", "max_c")):
            return dict(status="ask", mode="looks", message=f"How much {how}?",
                        options=[f"1 to 3 °C {how}", f"3 to 6 °C {how}", f"More than 6 °C {how}"])
        draft_name = lambda: "like-" + hashlib.md5(json.dumps([spec[k] for k in ("title", "spots", "countries", "without", "climate", "min_c", "max_c", "by_min", "by_max")]).encode()).hexdigest()[:16]  # noqa: E731
        go = draft_name()
        if spec.get("crop") and spec.get("towns") and spec["countries"]:  # real fields if the map has them, and otherwise the towns that grow it
            if real := agent.fields(spec):
                spec["spots"] = [dict(p, name=p["name"] or names.near(p["lat"], p["lon"])["name"]) for p in real]
            else:
                known = "_towns-" + hashlib.md5(json.dumps([spec["title"].lower(), sorted(spec["countries"])]).encode()).hexdigest()[:16]
                if not load(known) and (towns := agent.growers(spec["title"])):
                    save(known, dict(title=spec["title"], towns=towns))
                settle()
                save(f"_draft-{go}", spec)  # for a pin on a field they know
                return dict(status="ask", mode="looks", go=go, around=[spec["place"]["lat"], spec["place"]["lon"]], message=spec["towns_message"], options=(load(known) or spec)["towns"][:4])
            go = draft_name()
        save(f"_draft-{go}", spec)
        return dict(status="choose", mode="looks", go=go, title=spec.get("said_title") or spec["title"], message="", options=[], trying=[p["name"] for p in spec["spots"]])
    if point:  # the place they picked is one of the examples, and it is checked like the others
        spec["known"].insert(0, dict(name=names.near(q.lat, q.lon)["name"], lat=q.lat, lon=q.lon, half=(160, 160)))
    return begin_search(spec, q.sure, who)


def find(name):
    d = load(name) if re.fullmatch(r"[a-z0-9-]{1,130}", name) else None
    if not d:
        raise HTTPException(404, "No such search.")
    return d


def tile(d):
    return dict(id=d["id"], mode=d.get("mode", "changed"), status=d["status"], title=d["title"], titles=d.get("titles", {}), since=d["since"], places=len(fresh(d)),
                cover=COVERS.get(d["id"], d["places"][0]["place"]) if d["places"] else f"e{d['examples'].index(used(d)[0])}" if used(d) and d["status"] == "done" else "", home=HOME.index(d["id"]) if d["id"] in HOME else None, updated=d["updated"])


class SignIn(BaseModel):
    credential: str = Field(max_length=5000)


def about(p):
    return dict(client=people.CLIENT, email=p["email"], name=p["name"], left=people.left(p), daily=people.DAILY, searches=[tile(d) for d, _ in people.mine(p)],
                apps=[dict(id=i, **a) for i, a in p.get("apps", {}).items()])


@app.get("/me")
def me(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return about(people.who(request))


@app.post("/me")
def sign_in(q: SignIn, request: Request, response: Response):
    if not people.CLIENT:
        raise HTTPException(503, "Sign in is not set up yet.")
    try:
        people.sign_in(q.credential, people.who(request), request, response)
    except Exception as e:
        print("sign in failed:", type(e).__name__, flush=True)  # never the credential
        raise HTTPException(401, "Google could not confirm who you are. Please try again.")
    return dict(ok=True)


@app.delete("/me")
def sign_out(request: Request, response: Response, forget: bool = False):
    if forget:
        with lock:  # so nothing is written in between
            apps.forget(people.who(request)["id"])
            people.forget(people.who(request), request, response)
    else:
        people.sign_out(request, response)
    return dict(ok=True)


@app.delete("/me/apps/{grant}")
def disconnect(grant: str, request: Request):
    apps.disconnect(people.who(request)["id"], grant)
    return dict(ok=True)


class Answer(BaseModel):
    yes: bool


@app.get("/allow/{id}")
def allow(id: str, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return apps.request(id)


@app.post("/allow/{id}")
def allowed(id: str, a: Answer, request: Request):
    return dict(to=apps.answer(id, a.yes, people.who(request)))


@app.get("/changes")
def saved():
    """One of each kind, the newest. The others still open from their own address."""
    done = sorted((d for d in everything() if d["status"] == "done"), key=lambda d: (d["id"] not in HOME, -d["updated"]))
    out, titles, spots = [], set(), []
    for d in done:
        if not fresh(d) or d["id"] not in HOME and (d["id"] in featured.TITLES or d["id"].startswith("map-")):
            continue
        if d["id"] not in HOME:
            spot = [(e["lon"], e["lat"]) for e in d["examples"][:1] if d.get("mode") == "looks"]
            if d["title"].lower() in titles or any(agent.km(a, b) < 10 for a in spot for b in spots):
                continue
            spots += spot
        titles.add(d["title"].lower())
        out.append(d)
    return [tile(d) for d in sorted(out, key=lambda d: -d["updated"])]


@app.get("/changes/{name}")
def one(name: str):
    return public(find(name))


@app.get("/near")
def near(lat: float, lon: float):
    return names.near(round(lat, 3), round(lon, 3))


@app.get("/find")
def find_town(q: str):
    return names.find(q[:100]) or {}


@functools.lru_cache(500)  # about 40 MB. Drawing them again for every visitor kept the processor busy
def jpeg(lon, lat, year, box):
    out = io.BytesIO()
    judge.picture(lon, lat, year, box=box).convert("RGB").save(out, "JPEG", quality=88)
    return out.getvalue()


def shared(d, place=""):
    """The place that stands for a search when its link is shared: the one in the link, or else the cover. None if it has none to show."""
    found = [p["place"] for p in d["places"]]
    known = [e["place"] for e in d["examples"]] if d["mode"] == "changed" else []
    return next((p for p in (place, COVERS.get(d["id"]), *found[:1], *known[:1]) if p in found + known), None) if d["status"] == "done" else None


@app.get("/changes/{name}/{place}/preview.jpg")  # before the next one, which would take "preview" for a year
def preview_picture(name: str, place: str):
    d = public(find(name))
    if place != shared(d, place):
        raise HTTPException(404, "No such picture.")
    n, looks = sum(not p["old"] for p in d["places"]), d["mode"] == "looks"
    if looks and not d["examples"]:
        return RedirectResponse("/preview.jpg")
    if looks:
        right = next(p for p in d["places"] if p["place"] == place)
        two, labels = [("e0", agent.AFTER), (place, agent.AFTER)], (d["examples"][0]["name"].split(",")[0], right["region"] or right["country"] or right["name"])
    else:
        two = [(place, max(d["since"] - 1, agent.BEFORE)), (place, agent.AFTER)]
        labels = tuple(str(y) for _, y in two)
    try:
        with ThreadPoolExecutor(2) as ex:  # the apps that ask for it do not wait long
            left, right = ex.map(lambda x: picture(name, *x).body, two)
    except HTTPException:
        return RedirectResponse("/preview.jpg", headers={"Cache-Control": "no-store"})
    im = preview.draw((PAGE or "frontend/public") + "/preview.jpg", d["title"], f"{n} place{'s' * (n != 1)} found" if n else "", left, right, labels)
    return Response(im, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/changes/{name}/{place}/{year}.jpg")
def picture(name: str, place: str, year: int):
    """Only places in a saved search, so nobody can use this to fetch the whole planet. The first look at a year takes a few seconds."""
    d = find(name)
    p = next((p for p in d["places"] if p["place"] == place), None)
    if re.fullmatch(r"e\d{1,2}", place) and int(place[1:]) < len(d["examples"]):
        p = d["examples"][int(place[1:])]
    if not p or not agent.BEFORE <= year <= agent.AFTER:
        raise HTTPException(404, "No such picture.")
    try:
        im = jpeg(p["lon"], p["lat"], year, d.get("mode") != "looks")
    except Exception as e:
        print("picture", name, place, year, "failed:", repr(e)[:200], flush=True)
        raise HTTPException(503, "No clear picture right now.")
    return Response(im, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=604800"})


def draft(go):
    spec = load(f"_draft-{go}") if re.fullmatch(r"like-[0-9a-f]{16}", go) else None
    if not spec:
        raise HTTPException(404, "Please type your search again.")
    return spec


@app.get("/spots/{go}")
def spots(go: str):
    """The places to choose from. Apart from the answer to the question, because fetching and checking their pictures takes another 10 seconds."""
    spec = draft(go)
    if not spec.get("seen"):
        spec.update(spots=agent.typical(spec["title"], spec["spots"]), seen=True)
        settle()
        save(f"_draft-{go}", spec)
    return dict(spots=[p["name"] for p in spec["spots"]])


@app.get("/spots/{go}/{n}.jpg")
def spot_picture(go: str, n: int):
    """The places to choose from before a "looks like" search. Only ones the agent picked, so nobody can use this to fetch the whole planet."""
    spec = draft(go)
    if not spec.get("seen") or not 0 <= n < len(spec["spots"]):
        raise HTTPException(404, "No such picture.")
    try:
        im = jpeg(spec["spots"][n]["lon"], spec["spots"][n]["lat"], agent.AFTER, False)
    except Exception as e:
        print("spot picture", go, n, "failed:", repr(e)[:200], flush=True)
        raise HTTPException(503, "No clear picture right now.")
    return Response(im, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=604800"})


@app.post("/changes/{name}/more")
def more(name: str, request: Request):
    """Shows the ones already found at once. If that is not 20 yet, the search runs on. Its pictures are not paid for twice."""
    if people.too_many(people.who(request)):
        raise HTTPException(429, "That is a lot for one day. Please come back tomorrow. Saved searches still work.")
    with lock:
        d = find(name)
        if not public(d)["more"]:
            return public(d)
        go = len(fresh(d)) < MOST and d.get("pool") != []
        if go and not room():
            raise HTTPException(429, "Today's limit for new searches is reached. Please try again tomorrow.")
        d.update(want=MOST, note="", tries=0, started=time.time(), **(dict(status="running", step="Looking for more", updated=time.time()) if go else {}))
        save(name, d)
    if go:
        start(name)
    return public(d)


@app.post("/changes/{name}/flag")
def flag(name: str, f: Flag, request: Request):
    p = people.who(request)
    if people.too_many(p):
        raise HTTPException(429, "That is a lot for one day. Please come back tomorrow.")
    # "v" is a visitor without an account. We keep those to look at, but they hide nothing: one person could be many
    who = "v" * (not p["email"]) + hashlib.sha256(f"{name} {p['id'] if p['email'] else p['address']}".encode()).hexdigest()[:16]
    with lock:
        d = find(name)
        if d["status"] == "running":  # another copy is writing this file
            raise HTTPException(409, "Please wait until the search is done.")
        if f.place not in [p["place"] for p in d["places"]]:
            raise HTTPException(404, "No such place.")
        d["flags"][f.place] = sorted({*d["flags"].get(f.place, []), who})[:50]  # accounts first
        save(name, d)
    return dict(ok=True)


mcp, routes = connector.connect(saved, one, picture, spots, lambda who, **q: answer(Ask(**q), who))
app.router.routes.extend(routes)


@app.get("/mcp")
def opened_in_a_browser(request: Request):
    if "text/html" in request.headers.get("accept", ""):  # a person, so show how to use it
        return RedirectResponse(connector.SITE + "/?connect=1")
    return Response("Nothing to listen to here. Send a POST.", 405, {"Allow": "POST"}, "text/plain")


def home(s: str = "", p: str = ""):
    """The page. For a link to a search, with its own title and picture for the apps where it is shared."""
    try:
        d = public(find(s))
        place = shared(d, p)
    except HTTPException:
        place = None
    if not place:
        return HTMLResponse(INDEX)
    about = "Places that look alike, found with satellite data." if d["mode"] == "looks" else f"Real places before and after, from space. Found with satellite data and checked in pictures from {max(d['since'] - 1, agent.BEFORE)} and {agent.AFTER}."
    link = f"{connector.SITE}/?s={d['id']}" + f"&p={p}" * (p == place)
    return HTMLResponse(preview.tags(INDEX, d["title"], about, link, f"{connector.SITE}/changes/{d['id']}/{place}/preview.jpg", f"{d['title']}: two satellite pictures side by side."))


if PAGE:  # the built page, when the service also serves it. Last, so it hides nothing above
    app.add_api_route("/", home, methods=["GET", "HEAD"])
    app.mount("/", StaticFiles(directory=PAGE, html=True))
