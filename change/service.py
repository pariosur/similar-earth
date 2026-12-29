"""The change search as a web service. Run it from the repo root:

    CHANGE_TABLE=change.south_america poc/change-search/.venv/bin/uvicorn --app-dir change service:app --port 8090

POST /changes {"question": "..."}      a saved search, a question back, or a new search that has started
GET  /changes                          finished searches, for the home page
GET  /changes/ID                       the step it is at and the places so far
POST /changes/ID/flag {"place": "..."} "this is not one"
GET  /files/ID/PLACE_2018.jpg          pictures, 2018 and 2025

ponytail: one process, searches saved as files in SAVED, work done in threads. On Cloud Run, load(), save() and the pictures
move to Firestore and Cloud Storage, and start() makes a Cloud Task. There is no sign-in yet, so do not put it online.
"""
import hashlib
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import search as S  # first, so that search is the one in this folder
import agent
import judge

SAVED = os.environ.get("CHANGE_SAVED", S.HERE + "/data/searches")
TABLE = os.environ.get("CHANGE_TABLE", "change.world")
DAY_LIMIT = float(os.environ.get("CHANGE_DAY_LIMIT", 5))  # dollars
HOLD = 0.65  # kept free for each running search, the most one should cost
ENOUGH = 5  # with fewer examples than this, borrow from saved searches for the same thing elsewhere
FLAGS = 2  # different visitors before a place is hidden
judge.MAX_DOLLARS = float("inf")  # that cap is per process. Here a search makes at most 120 checks and the day has a limit
lock, jobs = threading.RLock(), ThreadPoolExecutor(2)
PICTURES = SAVED + "/pictures"  # apart from the searches, because everything in here is public
os.makedirs(PICTURES, exist_ok=True)


def load(name):
    try:
        with open(f"{SAVED}/{name}.json") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def save(name, doc):
    with lock:
        with open(f"{SAVED}/{name}.json.part", "w") as f:
            json.dump(doc, f, ensure_ascii=False)
        os.replace(f"{SAVED}/{name}.json.part", f"{SAVED}/{name}.json")


def everything():
    names = (f[:-5] for f in os.listdir(SAVED) if f.endswith(".json") and not f.startswith("_"))
    return [d for d in map(load, names) if d]


def spend(dollars):
    with lock:
        day = f"_spent_{time.strftime('%Y-%m-%d', time.gmtime())}"
        total = (load(day) or {"dollars": 0})["dollars"] + dollars
        if dollars:
            save(day, {"dollars": total})
        return total


def room():
    """Is there money left today for one more search, counting the ones still running?"""
    return spend(0) + HOLD * (1 + sum(d["status"] == "running" for d in everything())) <= DAY_LIMIT


def name_of(what, countries):
    """The same thing in the same area always gets the same id, so nobody pays for it twice."""
    area = "-".join(sorted(c.lower() for c in countries)) or "world"
    if len(area) > 30:
        area = hashlib.md5(area.encode()).hexdigest()[:10]
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"^(an?|the) ", "", what.lower())).strip("-")[:60] + "-" + area


def public(d):
    """What a visitor may see. Never the question as it was typed, or who asked."""
    out = {k: d[k] for k in ("id", "status", "step", "title", "what", "countries", "since", "note", "updated")}
    out["examples"] = [{k: e[k] for k in ("name", "lat", "lon", "source")} for e in d["examples"]]
    out["places"] = [{k: p[k] for k in ("place", "lat", "lon", "change")} for p in d["places"] if len(d["flags"].get(p["place"], [])) < FLAGS]
    return out


def pictures(name, places):
    def one(job):
        p, year = job
        f = f"{PICTURES}/{name}/{p['place']}_{year}.jpg"
        if not os.path.exists(f):
            judge.picture(p["lon"], p["lat"], year).convert("RGB").save(f, quality=88)
    os.makedirs(f"{PICTURES}/{name}", exist_ok=True)
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(one, [(p, y) for p in places for y in (agent.BEFORE, agent.AFTER)]))


def borrowed(d):
    return [e for o in everything() if o["what"] == d["what"] and o["id"] != d["id"] and o["status"] == "done" for e in o["examples"]]


def work(name):
    """Runs one search. Safe to run again after a crash: picture answers are kept, so they are not paid for twice."""
    d = load(name)
    before = S.billed[0]

    def step(text, **more):
        with lock:
            d.update(more, flags=load(name)["flags"], step=text, updated=time.time())
            save(name, d)

    def shown(yes):
        return [dict(place=str(c["id"]), lat=c["lat"], lon=c["lon"], change=c["change"]) for c in yes]
    try:
        if not d["examples"]:
            step("Looking for real examples")
            r = agent.examples(d["spec"])
            spend(r["cost"])
            step("Found examples", examples=[dict(name=e["name"], lat=e["lat"], lon=e["lon"], source=e["source"],
                                                  vector=((e["vector"][1] - e["vector"][0]) / S.STEP).round(2).tolist()) for e in r["good"]])
        use = d["examples"]
        if len(use) < ENOUGH:
            use = use + borrowed(d)
            step(d["step"], note="Few examples were found in this area, so these results are less certain.")
        if not use:
            return step("No examples found", status="none", note="No real examples were found to search with. Try another area or wording.")
        step("Searching for similar changes")
        paid = [0.0]

        def after(yes, checks):
            total = sum(c["cost"] for c in checks)
            spend(total - paid[0])
            paid[0] = total
            step(f"Checked {len(checks)} places", places=shown(yes))
        wide = not d["countries"] or len(d["countries"]) > 60  # reading the whole table would cost 63 cents a round
        yes, _ = S.search(d["what"], d["spec"]["lookalikes"], d["countries"], [np.array(e["vector"]) for e in use],
                          [(e["lon"], e["lat"]) for e in d["examples"]], table=TABLE + "_small" * wide, after=after)
        step("Saving pictures")
        pictures(name, d["places"])
        step("Done", status="done")
    except Exception as e:
        print("search", name, "failed:", repr(e)[:500], flush=True)
        step("Failed", status="failed", note="Something went wrong. Please try again.")
    finally:
        spend((S.billed[0] - before) / 2 ** 40 * 6.25)  # two searches at once are both charged for each other, which is on the safe side


def start(name):
    return jobs.submit(work, name)


@asynccontextmanager
async def begin(_):
    for d in everything():  # searches cut off by a restart
        if d["status"] == "running":
            start(d["id"])
    yield


app = FastAPI(title="Similar Earth change search", lifespan=begin)
app.mount("/files", StaticFiles(directory=PICTURES), name="files")


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Flag(BaseModel):
    place: str = Field(max_length=30)


@app.post("/changes")
def ask(q: Ask):
    if spend(0) >= DAY_LIMIT:
        raise HTTPException(429, "Today's limit for new searches is reached. Saved searches still work.")
    spec = agent.understand(q.question, {d["what"] for d in everything() if d["status"] in ("running", "done")})
    spend(spec["cost"])
    if spec["decision"] != "search":
        return dict(status=spec["decision"], message=spec["message"], options=spec["options"])
    if spec["mode"] == "looks":
        if not spec["place"]:
            return dict(status="ask", message="Which place should the results look like?", options=[])
        p, before = spec["place"], S.billed[0]
        r = S.looks(p["lat"], p["lon"], spec["countries"], spec["without"], spec["climate"], spec["min_c"], spec["max_c"], n=S.SHOWN)
        spend((S.billed[0] - before) / 2 ** 40 * 6.25)
        if r is None:
            return dict(status="ask", message="That point is in open water. Which place on land did you mean?", options=[])
        return dict(status="looks", title=spec["title"], like=p, places=r)
    name = name_of(spec["what"], spec["countries"])
    with lock:
        d = load(name)
        if d and d["status"] in ("running", "done"):
            return public(d)
        if not room():
            raise HTTPException(429, "Today's limit for new searches is reached. Saved searches still work.")
        d = dict(id=name, status="running", step="Starting", title=spec["title"], what=spec["what"], countries=spec["countries"], since=spec["since"],
                 note="", spec=spec, examples=[], places=[], flags={}, updated=time.time())
        save(name, d)
    start(name)
    return public(d)


def find(name):
    d = load(name) if re.fullmatch(r"[a-z0-9-]{1,100}", name) else None
    if not d:
        raise HTTPException(404, "No such search.")
    return d


@app.get("/changes")
def saved():
    done = sorted((d for d in everything() if d["status"] == "done"), key=lambda d: -d["updated"])
    return [dict(id=d["id"], title=d["title"], places=len(d["places"]), updated=d["updated"]) for d in done]


@app.get("/changes/{name}")
def one(name: str):
    return public(find(name))


@app.post("/changes/{name}/flag")
def flag(name: str, f: Flag, request: Request):
    who = hashlib.sha256(f"{name} {request.client.host}".encode()).hexdigest()[:16]  # ponytail: use the account once there is sign-in
    with lock:
        d = find(name)
        if f.place not in [p["place"] for p in d["places"]]:
            raise HTTPException(404, "No such place.")
        d["flags"][f.place] = sorted({*d["flags"].get(f.place, []), who})
        save(name, d)
    return dict(ok=True)
