"""Lets a person connect an app, such as Claude, to their account. The library (mcp.server.auth) speaks OAuth with the app. Here is what it
asks us: which apps exist, which person said yes, and which keys are good.

An app registers itself, sends the person to our page /?allow=ID, and gets a code when they press Allow. It trades the code for two keys: one
that works for an hour, and one to renew it. Each connection is one file, _grant-ID, with only the digests of its keys, so a leaked file opens
nothing. What an app asks for is kept per person in _asked-PERSON. Deleting the account deletes all of it."""
import asyncio
import hmac
import re
import secrets
import time
from urllib.parse import urlsplit

from fastapi import HTTPException
from mcp.server.auth.provider import AccessToken, AuthorizationCode, AuthorizeError, RefreshToken, RegistrationError, TokenError, construct_redirect_uri
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

import people
import store
from store import drop, load, lock, save

HOUR, KEEP = 3600, 90 * 86400  # seconds: how long a key works, and how long an unused connection lasts
WAIT, CODE = 900, 300  # seconds to press Allow, and for the app to use its code
CALLS, NEW, ASKED = 500, 2000, 1000  # calls a day for one person, apps registered a day by everybody, and questions kept for one person
waiting, codes = {}, {}  # ponytail: in memory, so a restart in the middle means connecting again. Needs the store with more than one copy


def tidy(d):
    for k in [k for k, x in d.items() if x["until"] < time.time()]:
        d.pop(k, None)


def safe(uri):
    """Where a code may be sent: a secure site, a program on their own computer, or an installed app. Never something a browser would run."""
    u = urlsplit(str(uri))
    return bool(u.scheme == "https" and u.hostname or u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1")
                or u.scheme not in ("http", "https", "javascript", "data", "file", "blob", "vbscript", "about", "view-source", "ws", "wss", "ftp") and u.scheme)


def plain(text):
    """Without the hidden characters that can turn text around or steer a terminal."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def asked(person, app, tool, about):
    """Keeps what was asked. Says no after too many calls in a day."""
    key = people.today(), "calls", person
    with lock:
        people.seen[key] = people.seen.get(key, 0) + 1
        if people.seen[key] > CALLS or not load("_person-" + person):  # or the account was deleted a moment ago
            return False
        doc = load("_asked-" + person) or dict(person=person, asked=[])
        doc["asked"] = [*doc["asked"], dict(at=round(time.time()), app=app, tool=tool, **about)][-ASKED:]
        save("_asked-" + person, doc)
    return True


def talked(q, who, out):
    """Keeps one step of a visit to the page: what they typed or picked, and what they got back. One file per visit. With the account if they are
    signed in, and otherwise with nothing that says who it was."""
    if not re.fullmatch(r"[a-z0-9]{16,32}", q.session):
        return
    try:
        with lock:
            doc = load("_talk-" + q.session) or dict(person="", talk=[])
            doc["person"] = who["id"] if who["email"] else doc["person"]
            said = {k: out[k] for k in ("status", "title", "message", "options", "trying", "id") if out.get(k)}
            doc["talk"] = [*doc["talk"], dict(at=round(time.time()), asked=q.model_dump(exclude_defaults=True, exclude={"session"}), said=said)][-ASKED:]
            save("_talk-" + q.session, doc)
    except OSError as e:  # losing a line is better than losing the search
        print("talk not saved:", repr(e)[:200], flush=True)


def replied(person, out):
    """Adds what we answered to the last thing an app asked."""
    with lock:
        if doc := load("_asked-" + person):
            doc["asked"][-1]["said"] = {k: v for k, v in out.items() if k != "next"}
            save("_asked-" + person, doc)


def disconnect(person, grant):
    with lock:
        p = load("_person-" + person)
        if p and p.get("apps", {}).pop(grant, None):
            save("_person-" + person, p)
            drop("_grant-" + grant)


def forget(person):
    """Call this before the account itself is deleted. The same person could sign up again, and must not find an old app still connected."""
    for grant in (load("_person-" + person) or {}).get("apps", {}):
        drop("_grant-" + grant)
    drop("_asked-" + person)
    for f in list(store.files()):  # ponytail: reads every visit. Keep a list with the account if this gets slow
        if f.startswith("_talk-") and (load(f[:-5]) or {}).get("person") == person:
            drop(f[:-5])


def request(id):
    """What the page shows before somebody says yes."""
    tidy(waiting)
    w = waiting.get(id)
    if not w:
        raise HTTPException(404, "This request is too old. Please connect again from your app.")
    u = urlsplit(str(w["params"].redirect_uri))
    return dict(app=w["app"], to=u.hostname if u.scheme == "https" else "the app on this computer")


def answer(id, yes, p):
    """The address to send the person back to, with a code if they said yes."""
    request(id)
    if yes and not p["email"]:
        raise HTTPException(401, "Please sign in first.")
    w = waiting.pop(id, None)
    if not w:
        raise HTTPException(404, "This request was already answered.")
    a = w["params"]
    if not yes:
        return construct_redirect_uri(str(a.redirect_uri), error="access_denied", state=a.state)
    code = secrets.token_urlsafe(32)
    tidy(codes)
    codes[code] = dict(until=time.time() + CODE, app=w["app"], code=AuthorizationCode(
        code=code, scopes=a.scopes or [], expires_at=time.time() + CODE, client_id=w["client"], code_challenge=a.code_challenge, redirect_uri=a.redirect_uri,
        redirect_uri_provided_explicitly=a.redirect_uri_provided_explicitly, resource=w["resource"], subject=p["id"]))
    return construct_redirect_uri(str(a.redirect_uri), code=code, state=a.state)


def keys(id, g):
    """New keys for a connection. The old ones stop working."""
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    g.update(access=people.digest(access), access_until=int(time.time()) + HOUR, refresh=people.digest(refresh), until=int(time.time()) + KEEP)
    save("_grant-" + id, g)
    return OAuthToken(access_token=f"{id}.{access}", refresh_token=f"{id}.{refresh}", expires_in=HOUR, scope=" ".join(g["scopes"]) or None)


def grant(token, kind):
    """The connection a key belongs to, if the key is right, not too old, and the person still has it."""
    id, _, secret = token.partition(".")
    if not (len(id) == 32 and id.isalnum() and secret):
        return None, None
    g = load("_grant-" + id)
    if not g or not hmac.compare_digest(g[kind], people.digest(secret)) or g["access_until" if kind == "access" else "until"] < time.time():
        return None, None
    p = load("_person-" + g["person"])
    return (id, g) if p and id in p.get("apps", {}) else (None, None)


class Apps:
    def __init__(self, site):
        self.site, self.resource = site, site + "/mcp"

    async def get_client(self, client_id):
        d = await asyncio.to_thread(load, "_app-" + client_id) if len(client_id) == 36 and client_id.replace("-", "").isalnum() else None
        return d and OAuthClientInformationFull.model_validate(d)

    async def register_client(self, client):
        if not client.redirect_uris or not all(map(safe, client.redirect_uris)):
            raise RegistrationError("invalid_redirect_uri", "Use https, or http on this computer.")
        doc = client.model_dump(mode="json", exclude_none=True)
        key = people.today(), "apps"
        with lock:
            people.seen[key] = people.seen.get(key, 0) + 1
        if len(str(doc)) > 8000 or people.seen[key] > NEW:
            raise RegistrationError("invalid_client_metadata", "Too long, or too many new apps today.")
        await asyncio.to_thread(save, "_app-" + client.client_id, doc)

    async def authorize(self, client, params):
        if params.resource and params.resource.rstrip("/") not in (self.resource, self.site):
            raise AuthorizeError("invalid_target", "This is not the address of our connector.")
        tidy(waiting)
        if len(waiting) > 5000:
            raise AuthorizeError("temporarily_unavailable", "Too many people are connecting. Try again in a few minutes.")
        id = secrets.token_urlsafe(24)
        waiting[id] = dict(until=time.time() + WAIT, params=params, client=client.client_id, app=plain(client.client_name or "")[:60] or "An app", resource=self.resource)
        return f"{self.site}/?allow={id}"

    async def load_authorization_code(self, client, code):
        tidy(codes)
        return codes[code]["code"] if code in codes else None

    async def exchange_authorization_code(self, client, code):
        c = codes.pop(code.code, None)  # works once
        if not c:
            raise TokenError("invalid_grant", "This code was already used.")

        def connect():
            id = secrets.token_hex(16)
            with lock:
                p = load("_person-" + code.subject)
                if not p:
                    raise TokenError("invalid_grant", "This account no longer exists.")
                p.setdefault("apps", {})[id] = dict(name=c["app"], at=round(time.time()))
                save("_person-" + code.subject, p)
                return keys(id, dict(person=code.subject, client=client.client_id, app=c["app"], scopes=code.scopes))
        return await asyncio.to_thread(connect)

    async def load_refresh_token(self, client, token):
        id, g = await asyncio.to_thread(grant, token, "refresh")
        return RefreshToken(token=token, client_id=g["client"], scopes=g["scopes"], expires_at=g["until"], resource=self.resource, subject=g["person"]) if id else None

    async def exchange_refresh_token(self, client, token, scopes):
        def renew():
            with lock:
                id, g = grant(token.token, "refresh")  # again, inside the lock, so a key is never renewed twice
                if not id:
                    raise TokenError("invalid_grant", "This key was already used.")
                return keys(id, g)
        return await asyncio.to_thread(renew)

    async def load_access_token(self, token):
        id, g = await asyncio.to_thread(grant, token, "access")
        return AccessToken(token=token, client_id=g["client"], scopes=g["scopes"], expires_at=g["access_until"], resource=self.resource, subject=g["person"],
                           claims=dict(app=g["app"])) if id else None

    async def revoke_token(self, token):
        await asyncio.to_thread(disconnect, token.subject, token.token.partition(".")[0])
