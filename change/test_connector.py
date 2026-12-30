"""Free checks of the connector and of signing in to it, over the network like a real app, with made-up searches.   python change/test_connector.py"""
import base64
import hashlib
import json
import os
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit

PORT = 8098
SITE = f"http://localhost:{PORT}"
os.environ.update(CHANGE_SAVED=tempfile.mkdtemp(), CHANGE_SITE=SITE)
import requests  # noqa: E402
import uvicorn  # noqa: E402

import service as V  # noqa: E402

A, P = V.apps, V.people
base = dict(step="Done", what="a gold mine", countries=["PE"], note="", updated=1, examples=[], flags={}, want=10, spec=dict(question="SECRET WORDS"))
place = dict(place="77", lat=-12.6, lon=-69.8, change="a clearing", old=None)
V.save("gold-mine-pe", dict(base, id="gold-mine-pe", title="New gold mines in Peru", status="done", since=2021, places=[place, dict(place, place="78", old=True)]))
V.save("airports", dict(base, id="airports", title="Airports", status="done", since=2018, places=[], examples=[dict(name=n, lat=19.0, lon=73.0, source="", vector=[1]) for n in ("Old Field", "")]))
V.save("busy", dict(base, id="busy", title="Busy", status="running", since=2018, places=[place], started=1))
V.judge.picture = lambda lon, lat, year, box=True: V.judge.Image.new("RGB", (64, 64))
server = uvicorn.Server(uvicorn.Config(V.app, port=PORT, log_level="error"))
threading.Thread(target=server.run, daemon=True).start()
while not server.started:
    time.sleep(.05)

for who in ("ana", "bob"):
    V.save("_person-g" + who, dict(id="g" + who, email=who + "@x.y", name=who, searches={}))
    V.save("_session-" + P.digest(who), dict(person="g" + who, until=time.time() + 999))
cookie = lambda who: {P.COOKIE: who} if who else {}  # noqa: E731
BACK, VERIFIER = "https://claude.ai/api/mcp/auth_callback", "v" * 60
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).decode().rstrip("=")


def register(back=BACK, name="Claude"):
    return requests.post(SITE + "/register", json=dict(client_name=name, redirect_uris=[back], token_endpoint_auth_method="none"))


def begin(client, back=BACK, **more):
    q = dict(response_type="code", client_id=client, redirect_uri=back, code_challenge=CHALLENGE, code_challenge_method="S256", state="s1", resource=SITE + "/mcp", **more)
    return requests.get(SITE + "/authorize", params=q, allow_redirects=False)


def ask_id(client):
    return parse_qs(urlsplit(begin(client).headers["location"]).query)["allow"][0]


def say(id, yes=True, who="ana"):
    return requests.post(f"{SITE}/allow/{id}", json=dict(yes=yes), cookies=cookie(who))


def token(client, **q):
    return requests.post(SITE + "/token", data=dict(client_id=client, **q))


def trade(client, code, verifier=VERIFIER):
    return token(client, grant_type="authorization_code", code=code, redirect_uri=BACK, code_verifier=verifier, resource=SITE + "/mcp")


def code_for(client, who="ana"):
    return parse_qs(urlsplit(say(ask_id(client), who=who).json()["to"]).query)["code"][0]


def rpc(key, method, **params):
    return requests.post(SITE + "/mcp", json=dict(jsonrpc="2.0", id=1, method=method, params=params),
                         headers={"accept": "application/json, text/event-stream", **({"authorization": "Bearer " + key} if key else {})})


def call(key, name, **a):
    return rpc(key, "tools/call", name=name, arguments=a).json()["result"]


# an app finds out by itself where to sign in
r = rpc("", "tools/list")
assert r.status_code == 401 and f'resource_metadata="{SITE}/.well-known/oauth-protected-resource/mcp"' in r.headers["www-authenticate"]
assert requests.get(SITE + "/.well-known/oauth-protected-resource/mcp").json()["authorization_servers"] == [SITE]
assert requests.get(SITE + "/.well-known/oauth-authorization-server").json()["registration_endpoint"] == SITE + "/register"

# the way it should go
app = register().json()["client_id"]
id = ask_id(app)
assert requests.get(f"{SITE}/allow/{id}").json() == dict(app="Claude", to="claude.ai"), "the person sees who asks and where they go back to"
assert say(id, who="").status_code == 401, "nobody can say yes without signing in"
to = say(id).json()["to"]
assert to.startswith(BACK + "?") and "state=s1" in to
code = parse_qs(urlsplit(to).query)["code"][0]
got = trade(app, code).json()
key = got["access_token"]
assert {t["name"] for t in rpc(key, "tools/list").json()["result"]["tools"]} == {"list_searches", "plan_search", "start_search", "get_search", "see_place"}
listed = str(call(key, "list_searches", question="gold mines near rivers"))
assert "New gold mines in Peru" in listed and "Busy" not in listed
text = call(key, "get_search", id="gold-mine-pe")["content"][0]["text"]
d = json.loads(text)
assert [p.get("looks_older_than_asked") for p in d["places"]] == [None, True] and "70%" in d["dates"] and "mistakes" in d["warning"]
assert "SECRET" not in text, "never the question as it was typed on the site"
assert [x["type"] for x in call(key, "see_place", id="gold-mine-pe", place="77")["content"]] == ["text", "image", "text", "image", "text", "text"]
air = json.loads(call(key, "get_search", id="airports")["content"][0]["text"])
assert air["places"] == [] and [k["place"] for k in air["known_places"]] == ["e0", "e1"] and air["known_places"][0]["name"] == "Old Field", "the places it learned from are part of the answer"
assert air["known_places"][1]["name"] and "vector" not in str(air) and "newer" not in air["about_known_places"], "one without a name gets the nearest town"
assert "known_places" not in d, "nothing to say when there are none"
assert [x["type"] for x in call(key, "see_place", id="airports", place="e1")["content"]].count("image") == 2
assert [V.connector.time_left(dict(seconds=s, left=l)) for s, l in ((5, 115), (60, 60), (150, 20), (260, 20))] == ["about 2 minutes", "about 1 minute", "almost done", "taking longer than usual"]
over = [dict(place, place=str(i), lat=y, lon=x) for i, (x, y) in enumerate([(-77.53, 38.94), (-76.78, 39.16)])]
V.save("virginia", dict(base, id="virginia", title="Virginia", status="done", since=2018, countries=["US"], spec=dict(region="Virginia"), places=over,
                        examples=[dict(name="", lat=p["lat"], lon=p["lon"], source="", vector=[1]) for p in reversed(over)]))
va = json.loads(call(key, "get_search", id="virginia")["content"][0]["text"])
assert [p["place"] for p in va["places"]] == ["0"] and [p["place"] for p in va["known_places"]] == ["e1"], "a place in Maryland is not shown, and the others keep their numbers"
for name, a, why in (("get_search", dict(id="nope"), "No such search"), ("get_search", dict(id="../_spent"), "No such search"), ("see_place", dict(id="busy", place="77"), "not finished"),
                     ("see_place", dict(id="gold-mine-pe", place="99"), "No such picture"), ("list_searches", {}, "question")):
    r = call(key, name, **a)
    assert r["isError"] and why in str(r["content"]), (name, a, r)
kept = V.load("_asked-gana")["asked"]
assert kept[0]["question"] == "gold mines near rivers" and kept[0]["app"] == "Claude" and kept[1]["search"] == "gold-mine-pe"

# new searches. Nothing here calls Gemini or starts a real one
C, started = V.connector, []
C.WAIT, V.start = 3, started.append
say_back = dict(decision="search", mode="changed", message="", options=[], cost=0, known=[], region="", since=2018, narrower=["Only big ones"])
heard = lambda what="a solar farm", **x: setattr(V.agent, "understand", lambda q, *_: dict(say_back, what=what, countries=["CL"], title="New: " + what, **x))  # noqa: E731
put = lambda id, **x: V.save(id, dict(V.load(id), **x))  # noqa: E731
tool = lambda name, k=None, **a: json.loads(call(k or key, name, **a)["content"][0]["text"])  # noqa: E731
left = lambda: requests.get(SITE + "/me", cookies=cookie("ana")).json()["left"]  # noqa: E731
heard()
plan = tool("plan_search", question="PRIVATE solar farms in Chile")
assert plan["status"] == "ready" and plan["will_look_for"] == "A solar farm" and plan["new_searches_left_today"] == 3 and not started, "planning starts nothing"
new = tool("start_search", go=plan["go"])
assert new["status"] == "running" and started == [new["id"]] and left() == 2 and "PRIVATE" not in str(new), "one search, and the page counts it too"
assert tool("start_search", go=plan["go"])["status"] == "running" and len(started) == 1 and left() == 2, "asking twice starts it once"
put(new["id"], status="check", examples=[dict(name=n, lat=-23.0, lon=-70.0 - i, source="", vector=[1]) for i, n in enumerate("AB")])
d = tool("get_search", id=new["id"])
assert d["status"] == "check_examples" and [e["example"] for e in d["examples"]] == ["e0", "e1"] and len(d["examples"][0]["pictures"]) == 2 and left() == 3, "it shows what it would learn from"
assert tool("start_search", go=new["id"], leave_out=["e0"])["status"] == "running" and len(started) == 2 and left() == 2, "a yes goes on, and counts once"
assert [e.get("out") for e in V.load(new["id"])["examples"]] == [True, False]
assert V.load("_asked-gana")["asked"][-1]["said"]["status"] == "running", "we keep what we answered"
heard("a dam")
dam = tool("plan_search", question="dams in Chile")["go"]
assert "still running" in tool("start_search", go=dam)["message"], "one at a time"
t0 = time.time()
assert tool("get_search", id=new["id"])["status"] == "running" and 2 < time.time() - t0 < 6, "it waits a little"
threading.Timer(1, lambda: put(new["id"], status="done", places=[place])).start()
done = tool("get_search", id=new["id"])
assert done["status"] == "done" and len(done["places"]) == 1, "and answers when it is done"
put("busy", status="running", updated=time.time())
C.WAITERS, t0 = 0, time.time()
assert tool("get_search", id="busy")["status"] == "running" and time.time() - t0 < 1, "too many are waiting already, so nobody else holds a request"
C.WAITERS = 20
put("busy", updated=time.time() - 7200)
assert tool("get_search", id="busy")["status"] == "failed", "one that died does not look like it is running forever"
heard()
assert tool("plan_search", question="solar farms in Chile again")["id"] == new["id"], "a search that exists is free"
two = tool("start_search", go=dam)["id"]
put(two, status="none", note="No real examples were found.")
assert tool("get_search", id=two) == dict(id=two, title="New: a dam", link=f"{SITE}/?s={two}", status="found_nothing", message="No real examples were found.") and left() == 2, "nothing found does not count"
for what in ("a port", "a road"):
    heard(what)
    put(tool("start_search", go=tool("plan_search", question=what)["go"])["id"], status="done", places=[place])
heard("a mall")
mall = tool("plan_search", question="malls")
assert mall["new_searches_left_today"] == 0 and "used your 3" in tool("start_search", go=mall["go"])["message"], "three a day"
n = len(started)
V.agent.understand = lambda q, *_: dict(say_back, decision="ask", message="Where?", options=["Chile"])
assert tool("plan_search", question="new things")["ask_the_user"] == "Where?"
V.agent.understand = lambda q, *_: dict(say_back, decision="refuse", message="Not that.")
assert tool("plan_search", question="find my neighbor") == dict(status="refused", message="Not that.")
V.agent.understand = lambda q, *_: dict(say_back, decision="refuse", message="Not that.", options=["This"])
assert tool("plan_search", question="find my neighbor")["these_would_work"] == ["This"]
V.agent.understand = lambda q, *_: dict(say_back, mode="looks", title="Lakes", countries=[], without=[], climate="any", min_c=None, max_c=None, by_min=None, by_max=None,
                                        place=1, spots=[dict(name="A", lat=1, lon=2), dict(name="B", lat=3, lon=4)])
V.agent.typical = lambda title, spots: spots
d = tool("plan_search", question="lakes")
assert d["status"] == "choose" and [p["name"] for p in d["places"]] == ["A", "B"] and d["places"][1]["picture"].endswith(f"/spots/{d['go']}/1.jpg")
kept, V.looks = V.looks, lambda p, *a: dict(id=p["name"], title="", status="done")
assert tool("start_search", go=d["go"], spot=1)["id"] == "B"
V.looks = kept
V.agent.understand = lambda q, *_: 1 / 0
assert "taking too long" in str(call(key, "plan_search", question="new roads"))
for name, a, why in (("start_search", dict(go="nope"), "type your search again"), ("start_search", dict(go="../_person-gana"), "type your search again"), ("start_search", dict(go=""), "go"),
                     ("plan_search", dict(question="x"), "question"), ("plan_search", dict(question="x" * 501), "question")):
    got_back = call(key, name, **a)
    assert got_back["isError"] and why in str(got_back["content"]), (name, a, got_back)
other_key = trade(app, code_for(app, "bob")).json()["access_token"]
V.save("_spent_" + P.today() + "_x", dict(dollars=V.DAY_LIMIT))
assert "Today's limit" in str(call(other_key, "start_search", go=mall["go"])), "no money left today"
assert "Today's limit" in str(call(other_key, "plan_search", question="new roads"))
V.store.drop("_spent_" + P.today() + "_x")
P.ASKS = 0
assert "lot of questions" in str(call(other_key, "plan_search", question="new roads")), "the same limit on questions as the page"
P.ASKS = 40
assert len(started) == n, "none of those started anything"
assert [x["question"] for x in V.load("_asked-gana")["asked"] if x["tool"] == "plan_search"][0] == "PRIVATE solar farms in Chile"

# the ways it should not
assert say(id).status_code == 404, "a request is answered once"
assert trade(app, code).status_code == 400, "a code works once"
assert trade(app, code_for(app), verifier="w" * 60).status_code == 400, "a stolen code is useless without the app's own secret"
other = register(name="Other").json()["client_id"]
assert trade(other, code_for(app)).status_code == 400, "and another app cannot use it"
for bad in ("http://evil.example/x", "javascript:alert(1)", "data:text/html,x", "file:///etc/passwd"):
    assert register(back=bad).status_code == 400, bad
assert register(back="http://localhost:1234/cb").status_code == 201 and register(back="cursor://back/x").status_code == 201
odd = ask_id(register(name="\u001b[2J\u202eBank").json()["client_id"])
assert requests.get(f"{SITE}/allow/{odd}").json()["app"] == "[2J Bank", "no hidden characters in its name"
assert register(name="x" * 9000).status_code == 400
assert begin(app, back="https://evil.example/x").status_code == 400, "only the address it registered"
assert "error=access_denied" in say(ask_id(app), yes=False).json()["to"]
assert "error=invalid_target" in requests.get(SITE + "/authorize", params=dict(response_type="code", client_id=app, redirect_uri=BACK, code_challenge=CHALLENGE,
                                              code_challenge_method="S256", resource="https://other.example/mcp"), allow_redirects=False).headers["location"]
gid, _, secret = key.partition(".")
for wrong in ("", "x", gid, gid + ".", gid + ".wrong", got["refresh_token"], "../_person-gana." + secret, "ana"):
    assert rpc(wrong or "none", "tools/list").status_code == 401, wrong
assert secret not in open(f"{V.SAVED}/_grant-{gid}.json").read(), "a leaked file opens nothing"
assert requests.get(SITE + "/changes/_grant-" + gid).status_code == 404 and requests.get(SITE + "/changes/_asked-gana").status_code == 404

# renewing, and keys that got old
renew = lambda t, c=app: token(c, grant_type="refresh_token", refresh_token=t)  # noqa: E731
assert renew(got["refresh_token"], other).status_code == 400, "not by another app"
new = renew(got["refresh_token"]).json()
assert rpc(key, "tools/list").status_code == 401 and rpc(new["access_token"], "tools/list").status_code == 200 and renew(got["refresh_token"]).status_code == 400
g = V.load("_grant-" + gid)
V.save("_grant-" + gid, dict(g, access_until=1))
assert rpc(new["access_token"], "tools/list").status_code == 401, "an hour later"
V.save("_grant-" + gid, g)

# taking it back
bob = trade(app, code_for(app, "bob")).json()["access_token"]
mine = requests.get(SITE + "/me", cookies=cookie("ana")).json()["apps"]
assert [(a["id"], a["name"]) for a in mine] == [(gid, "Claude")]
requests.delete(f"{SITE}/me/apps/{gid}", cookies=cookie("bob"))
assert rpc(new["access_token"], "tools/list").status_code == 200, "only by the person it belongs to"
requests.delete(f"{SITE}/me/apps/{gid}", cookies=cookie("ana"))
assert rpc(new["access_token"], "tools/list").status_code == 401 and rpc(bob, "tools/list").status_code == 200
call(bob, "list_searches", question="x")
requests.delete(SITE + "/me?forget=true", cookies=cookie("bob"))
assert rpc(bob, "tools/list").status_code == 401 and not V.load("_asked-gbob"), "deleting the account ends it and deletes what was asked"
assert not A.asked("gbob", "Claude", "list_searches", {}) and not V.load("_asked-gbob"), "a slow call writes nothing back"
V.save("_person-gbob", dict(id="gbob", email="bob@x.y", name="bob", searches={}))
assert rpc(bob, "tools/list").status_code == 401, "also after signing up again"
A.CALLS = 0
ana = trade(app, code_for(app)).json()["access_token"]
assert "lot of requests" in str(call(ana, "list_searches", question="x"))

get = lambda accept: requests.get(SITE + "/mcp", headers=dict(accept=accept), allow_redirects=False).status_code  # noqa: E731
assert (get("text/event-stream"), get("text/html")) == (405, 307), "an assistant hears that there is nothing to listen to, and a person sees how to use it"
print("all good")
