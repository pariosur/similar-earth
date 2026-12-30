"""Who is asking, which searches are theirs, and how many new ones they may still start.

A visitor gets a cookie with their first new search. Signing in with Google moves that search into their account.
We keep the account id, email and name, and the list of their searches. Never the words they typed."""
import hashlib
import os
import secrets
import time

from store import drop, load, lock, save

CLIENT = os.environ.get("CHANGE_GOOGLE_CLIENT", "850854650458-sbmhfs6o3r8c0tn9n1hmkaq6eh4qfacl.apps.googleusercontent.com")  # public. It only works on the addresses listed in the Google console
FREE = int(os.environ.get("CHANGE_FREE", 1))  # new searches without an account, ever
DAILY = int(os.environ.get("CHANGE_DAILY", 3))  # new searches a day with one
ASKS = int(os.environ.get("CHANGE_ASKS", 40))  # questions a day from one person or address, also the free ones. Each costs us up to a few cents
PROXY = os.environ.get("CHANGE_PROXY", "")  # address of our own server when similar.earth passes visitors on from there. It adds their address before its own
COOKIE, KEEP = "__session", 90 * 86400  # the only cookie Firebase Hosting lets through, and seconds until they have to sign in again
seen = {}  # ponytail: searches and questions today by network address, in memory. Old days go when it restarts. Move to Firestore if Cloud Run runs more than one copy


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def today():
    return time.strftime("%Y-%m-%d", time.gmtime())


def address(request):
    """On Cloud Run, Google adds the real address at the end of this header. Anything before it was sent by the visitor and can be made up."""
    if "K_SERVICE" in os.environ:
        seen = [x.strip() for x in request.headers.get("x-forwarded-for", "").split(",")]
        return seen[-2] if len(seen) > 1 and seen[-1] == PROXY else seen[-1]
    return request.client.host


def who(request):
    """The person behind the cookie, or a new visitor that is not saved yet."""
    token = request.cookies.get(COOKIE, "")
    s = load("_session-" + digest(token)) if token else None
    p = load("_person-" + s["person"]) if s and s["until"] > time.time() else None
    return dict(p or dict(id="v" + secrets.token_hex(12), email="", name="", searches={}), known=bool(p), address=address(request))


def session(person, request, response):
    token = secrets.token_urlsafe(32)
    save("_session-" + digest(token), dict(person=person, until=time.time() + KEEP))  # only the digest, so a leaked file signs nobody in
    response.set_cookie(COOKIE, token, max_age=KEEP, httponly=True, samesite="lax", secure=request.url.hostname not in ("localhost", "127.0.0.1"))


def remember(p, search, new=False):
    """Puts a search in their list. A visitor only gets a list with their first new search, not for looking around."""
    with lock:
        doc = load("_person-" + p["id"]) or (new and {k: p[k] for k in ("id", "email", "name", "searches")})
        if not doc:
            return
        old = doc["searches"].pop(search, {})  # out and in again, so the last one asked for is at the end
        doc["searches"][search] = dict(at=time.time(), day=today() if new else old.get("day", ""))
        save("_person-" + p["id"], doc)
        if new and not p["email"]:
            seen[today(), p["address"]] = seen.get((today(), p["address"]), 0) + 1


def too_many(p):
    """Counts one more question. Without this, one person could use up everybody's daily limit with "looks like" searches."""
    key = today(), "asks", p["id"] if p["email"] else p["address"]
    with lock:
        seen[key] = seen.get(key, 0) + 1
        return seen[key] > ASKS


def mine(p):
    """Their searches that still exist, last one first."""
    doc = load("_person-" + p["id"]) or p
    return [(d, s["day"]) for name, s in reversed(doc["searches"].items()) if (d := load(name))]


def left(p):
    """New searches they may still start. One that failed or found nothing is not counted."""
    count = sum(bool(day) and (not p["email"] or day == today()) and d["status"] not in ("failed", "none") for d, day in mine(p))
    return max((DAILY if p["email"] else FREE) - count, 0)


def stop(p):
    """Why this person may not start a new search now, or None."""
    if any(day and d["status"] == "running" for d, day in mine(p)):
        return dict(status="refuse", message="Your last search is still running. You can start another one when it is done.", options=[])
    if p["email"]:
        return None if left(p) else dict(status="refuse", message=f"You have used your {DAILY} new searches for today. You get {DAILY} more tomorrow. Opening saved searches is always free.", options=[])
    if left(p) and seen.get((today(), p["address"]), 0) < 3 * FREE:  # more than one, so an office or a school is not blocked after the first
        return None
    return dict(status="signin", message=f"Your free search is used. Sign in to run this one. You get {DAILY} new searches a day.", options=[])


def google(credential, audience=CLIENT):
    """What Google says about the person. Fails if the credential is not from Google, is too old, or was made for another site."""
    from google.auth.transport import requests
    from google.oauth2 import id_token
    return id_token.verify_oauth2_token(credential, requests.Request(), audience)


def sign_in(credential, visitor, request, response):
    g = google(credential)
    name = "g" + digest(g["sub"])[:24]
    with lock:
        doc = load("_person-" + name) or dict(id=name, searches={})
        doc.update(email=g["email"], name=g.get("name", ""))
        if not visitor["email"]:
            for s, x in visitor["searches"].items():  # the free one does not count towards today's
                doc["searches"].setdefault(s, dict(x, day=""))
        save("_person-" + name, doc)
        sign_out(request, response)
        if not visitor["email"]:
            drop("_person-" + visitor["id"])
    session(name, request, response)


def sign_out(request, response):
    drop("_session-" + digest(request.cookies.get(COOKIE, "")))
    response.delete_cookie(COOKIE)


def forget(p, request, response):
    """Deletes the account. The searches stay, because nothing in them says who asked."""
    drop("_person-" + p["id"])
    sign_out(request, response)
