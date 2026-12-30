"""Free checks of accounts and limits, with made-up searches and a made-up Google. Run it from the repo root."""
import os
import tempfile
from types import SimpleNamespace

os.environ.update(CHANGE_SAVED=tempfile.mkdtemp(), CHANGE_DAY_LIMIT="1000", CHANGE_GOOGLE_CLIENT="", CHANGE_FREE="1", CHANGE_DAILY="3")
import service as V  # noqa: E402
from fastapi import HTTPException, Response  # noqa: E402

P = V.people
word = [0]


def understand(q, saved, looks):
    return dict(cost=0, decision="search", mode="changed", what=q, title=q, countries=["PE"], since=2018, narrower=[])


V.agent.understand, V.start = understand, lambda name: None  # a search stays "running" until end() is called


class Browser:
    """Keeps its cookie, like a real one."""
    def __init__(self, ip):
        self.ip, self.cookie = ip, None

    def __call__(self, f, *a, **k):
        r = Response()
        cookies = {P.COOKIE: self.cookie} if self.cookie else {}
        out = f(*a, SimpleNamespace(client=SimpleNamespace(host=self.ip), cookies=cookies, url=SimpleNamespace(hostname="similar.earth")), r, **k)
        for h in (v.decode() for n, v in r.raw_headers if n == b"set-cookie"):
            self.cookie = h.split(";")[0].split("=", 1)[1].strip('"') or None
            assert "HttpOnly" in h and "SameSite=lax" in h and "Secure" in h or not self.cookie, h
        return out

    def new(self, text=None, **k):
        word[0] += 1
        return self(V.asked, V.Ask(question=text or f"thing {word[0]}", sure=True, **k))

    def me(self):
        return self(V.me)


def end(name, status="done"):
    V.save(name, dict(V.load(name), status=status))


def refused(f, code):
    try:
        f()
    except HTTPException as e:
        return e.status_code == code
    return False


ana = Browser("1")
assert (ana.me()["left"], ana.me()["searches"], ana.cookie) == (1, [], None), "looking around sets no cookie"
a = ana.new("a mine")["id"]
assert ana.cookie and [s["id"] for s in ana.me()["searches"]] == [a]
assert "still running" in ana.new()["message"], "one at a time"
end(a, "failed")
assert ana.me()["left"] == 1, "a search that failed is not counted"
assert ana.new("a mine")["id"] == a
end(a)
assert ana.me()["left"] == 0
no = ana.new("a dam")
assert (no["status"], no["go"]) == ("signin", "dam-pe") and not V.load("dam-pe"), "the second one needs an account"
assert ana.new("a mine")["id"] == a, "a saved search is always free"
assert ana(V.asked, V.Ask(go="dam-pe"))["status"] == "signin", "saying yes is not a way around it"
assert ana(V.asked, V.Ask(of=a, since=2021))["status"] == "signin", "and neither is another year"

made = 0
for _ in range(5):  # a private window each time, from the same address
    r = Browser("1").new()
    made += "id" in r
assert made == 1, "the address had started two: the one that failed and its second try"
assert "id" in Browser("2").new(), "other addresses are not blocked"

assert refused(lambda: ana(V.sign_in, V.SignIn(credential="x")), 503), "no client id, no sign in"
P.CLIENT = "ours"
assert refused(lambda: ana(V.sign_in, V.SignIn(credential="a.b.c")), 401), "the real check turns down a made-up credential"
P.google = lambda c: dict(sub=c, email=c + "@example.com", name=c.title())
old = ana.cookie
ana(V.sign_in, V.SignIn(credential="ana"))
assert (ana.me()["name"], ana.me()["left"], [s["id"] for s in ana.me()["searches"]]) == ("Ana", 3, [a]), "the free search moves along and is not counted again"
thief = Browser("9")
thief.cookie = old
assert thief.me()["email"] == "" and thief.me()["searches"] == [], "the old cookie is dead"
assert old not in str(os.listdir(V.SAVED)) and ana.cookie not in str(os.listdir(V.SAVED)), "cookies are not kept readable"

assert ana(V.asked, V.Ask(go="dam-pe"))["id"] == "dam-pe", "what they asked for is still there after signing in"
end("dam-pe")
for left in (1, 0):
    end(ana.new()["id"])
    assert ana.me()["left"] == left
assert "tomorrow" in ana.new()["message"]
phone = Browser("5")
phone(V.sign_in, V.SignIn(credential="ana"))
assert phone.me()["left"] == 0 and len(phone.me()["searches"]) == 4, "the same account on another device"
today, P.today = P.today, lambda: "2999-01-01"
assert phone.me()["left"] == 3
P.today = today

assert "email" not in str(V.saved()) + str(V.one(a)) and "example.com" not in str(V.saved()) + str(V.one(a)), "nobody sees who asked"
gone = phone.cookie
phone(V.sign_out)
assert phone.cookie is None and phone.me()["email"] == "" and ana.me()["email"], "signing out on one device leaves the other"
phone.cookie = gone
assert phone.me()["email"] == ""
V.S.looks = lambda *a, **k: [dict(row=1, col=1, lat=10, lon=10, warmer=None)]
V.names.near = lambda lat, *_: dict(name=f"Town {lat}", region=f"R{lat}", country="C")
like = lambda b, lat: b(V.asked, V.Ask(lat=lat, lon=0))  # noqa: E731
eva = Browser("7")
first = like(eva, 1)["id"]
end(first)
assert eva.me()["left"] == 0 and like(eva, 1)["id"] == first, "a search for places that look alike counts too, and the same one again is free"
no = like(eva, 2)
assert no["status"] == "signin" and eva.new()["status"] == "signin", "one free search, of either kind"
eva(V.sign_in, V.SignIn(credential="eva"))
end(eva(V.asked, V.Ask(go=no["go"]))["id"])
assert eva.me()["left"] == 2, "it goes on after signing in, and counts"
end(like(eva, 3)["id"], "none")
assert eva.me()["left"] == 2, "one that found nothing does not"
for lat in (4, 5):
    end(like(eva, lat)["id"])
assert "tomorrow" in like(eva, 6)["message"] and "tomorrow" in eva.new()["message"]
eva(V.sign_out, forget=True)
ana(V.sign_out, forget=True)
assert not any(f.startswith("_person-g") for f in os.listdir(V.SAVED)) and V.load(a), "the account is gone, the public search stays"

# deleting the account must not give three more, or let an old cookie in
eve = Browser("20")
eve(V.sign_in, V.SignIn(credential="eve"))
stolen, made = eve.cookie, 0
for _ in range(4):
    for _ in range(3):
        r = eve.new()
        made += "id" in r
        if "id" in r:
            end(r["id"])
    eve(V.sign_out, forget=True)
    eve(V.sign_in, V.SignIn(credential="eve"))
assert made == 6, made
spy = Browser("21")
spy.cookie = stolen
# the session file of another device, which deleting the account does not find
V.save("_session-" + P.digest(stolen), dict(person="g" + P.digest("eve")[:24], born="before", until=V.time.time() + 999))
assert spy.me()["email"] == "" and eve.me()["email"], "a cookie from before does not open the new account"
who = P.who(SimpleNamespace(client=SimpleNamespace(host="20"), cookies={P.COOKIE: eve.cookie}))
eve(V.sign_out, forget=True)
P.remember(who, a, new=True)
assert not V.load("_person-" + who["id"]), "a slow search does not bring a deleted account back"

P.ASKS, bot = 5, Browser("66")
codes = [refused(lambda: bot(V.asked, V.Ask(question="ab")), 429) for _ in range(7)]
assert codes == [False] * 5 + [True] * 2, "nobody can use up the day for everyone"
P.ASKS = 1000

P.google, V.URL, V.ROBOT = lambda c, audience: dict(email=c, email_verified=True), "https://us", "robot"
runs = []
V.work = runs.append
call = lambda token: V.run(b, SimpleNamespace(headers={"authorization": f"Bearer {token}"}))
b = Browser("7").new()["id"]
assert refused(lambda: call("ana@example.com"), 403) and not runs, "only the queue may start work this way"
call("robot")
end(b)
call("robot")
assert runs == [b], "sent twice, done once"
V.ROBOT = ""
assert refused(lambda: call(""), 403), "closed while it is not set up"

os.environ["K_SERVICE"] = "x"
assert P.address(SimpleNamespace(headers={"x-forwarded-for": "1.1.1.1, 2.2.2.2"})) == "2.2.2.2", "a made-up address in front does not count"
assert P.address(SimpleNamespace(headers={"x-forwarded-for": "2.2.2.2,66.102.8.34"})) == "2.2.2.2", "through Firebase Hosting"
assert P.address(SimpleNamespace(headers={"x-forwarded-for": "1.1.1.1, 66.102.8.34, 2.2.2.2"})) == "2.2.2.2", "nobody can pretend to come through it"
home = [P.address(SimpleNamespace(headers={"x-forwarded-for": x})) for x in ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1", "::ffff:2.2.2.2")]
assert home[0] == home[1] != home[2] and home[3] == "2.2.2.2", "one home has billions of IPv6 addresses, and counts once"
V.people.load.__globals__["DISK"] = "x"
V.save("kept", dict(status="done"))
os.remove(f"{V.SAVED}/kept.json")
V.load("kept")["status"] = "changed"
assert V.load("kept") == dict(status="done"), "kept in memory, and nobody can change it by accident"
V.save("kept", dict(status="running"))
os.remove(f"{V.SAVED}/kept.json")
assert V.load("kept") is None, "a running search is read again every time"
import builtins, errno, store
real, stale = builtins.open, [2]
def flaky(*a, **k):
    if stale[0]:
        stale[0] -= 1
        raise OSError(errno.ESTALE, "Stale file handle")
    return real(*a, **k)
store.save("replaced", dict(ok=True))
store.kept.clear()
builtins.open = flaky
try:
    assert store.load("replaced") == dict(ok=True) and not stale[0], "a file that is replaced while it is read is read again"
finally:
    builtins.open = real
store.drop("replaced")
print("all good")
