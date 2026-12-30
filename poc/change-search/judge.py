"""Ask Gemini what changed at a place, from Sentinel-2 pictures. Answers and pictures are cached under data/judge/.
Pictures: Copernicus Sentinel-2 L2A from the Microsoft Planetary Computer, clearest May to September scene of each year."""
import base64
import hashlib
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict

import google.auth
import google.auth.transport.requests
import numpy as np
import rasterio
from PIL import Image, ImageDraw
from rasterio.warp import transform
from rasterio.windows import Window

ROOT = os.environ.get("CHANGE_DISK", os.path.dirname(os.path.abspath(__file__)) + "/data") + "/judge/"
os.makedirs(ROOT, exist_ok=True)
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="1", GDAL_HTTP_TIMEOUT="60", GDAL_CACHEMAX="64")  # MB. By default it keeps 5% of the memory
PC = "https://planetarycomputer.microsoft.com/api/"
PROJECT, MODEL = "tierra-ai", os.environ.get("JUDGE_MODEL", "gemini-3.8-flash")
# dollars per token in and out, December 2026. The 3.5 Flash-Lite price is a guess, set high.
# The first is the price from January 1, 2027, double the one before, so the daily limit never counts too little
PRICE = {"gemini-3.8-flash": (1.5e-6, 7.5e-6), "gemini-3.1-flash-lite": (0.25e-6, 1.5e-6), "gemini-3.5-flash-lite": (0.30e-6, 2.5e-6)}[MODEL]
MAX_DOLLARS = 2.5  # per process
LIGHT = {"thinkingConfig": {"thinkingLevel": "LOW"}, "mediaResolution": "MEDIA_RESOLUTION_MEDIUM"}
WIDE = 256  # pixels of 10 m on one side of a picture
lock, tokens = threading.Lock(), {}
places, bill = defaultdict(threading.Lock), [0.0]


def fetch(url, body=None, headers=None):
    for k in range(6):
        try:
            r = urllib.request.Request(url, json.dumps(body).encode() if body else None,
                                       {"Content-Type": "application/json", "User-Agent": "research-script", **(headers or {})})
            return json.loads(urllib.request.urlopen(r, timeout=45).read())
        except urllib.error.HTTPError as e:
            if e.code not in (408, 429, 500, 502, 503, 504) or k == 5:
                raise RuntimeError(f"{e.code} {e.read()[:300]}") from e
        except OSError:
            if k == 5:
                raise
        time.sleep(2 ** k)


def token(kind):
    with lock:
        if kind not in tokens or time.time() - tokens[kind][1] > 1500:
            tokens[kind] = fetch(PC + "sas/v1/token/sentinel-2-l2a")["token"] if kind == "sas" else google_token(), time.time()
        return tokens[kind][0]


def google_token():
    """From "gcloud auth application-default login" on a laptop, and from the service's own identity on Cloud Run."""
    who, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    who.refresh(google.auth.transport.requests.Request())
    return who.token


def window(href, lon, lat, size, band):
    with rasterio.open("/vsicurl/" + href + "?" + token("sas")) as ds:
        x, y = transform("EPSG:4326", ds.crs, [lon], [lat])
        r, c = ds.index(x[0], y[0])
        return ds.read(band, window=Window(c - size // 2, r - size // 2, size, size), boundless=True, fill_value=0)


def soften(f, lon, lat):
    """Snow and bright sand are plain white in the ready-made picture. Then use the raw bands, with the brightness set for this place."""
    a = np.asarray(Image.open(f + ".png"))
    if not os.path.exists(f + ".json") or (a.max(axis=2) >= 250).mean() < .35:
        return f + ".png"
    if not os.path.exists(f + "_raw.png"):
        item = fetch(PC + "stac/v1/collections/sentinel-2-l2a/items/" + json.load(open(f + ".json"))["id"])
        b = np.stack([window(item["assets"][k]["href"], lon, lat, a.shape[0], 1) for k in ("B04", "B03", "B02")], -1).astype("f4")
        lo, hi = np.percentile(b[b > 0], (1, 99)) if (b > 0).any() else (0, 1)
        lo = min(lo, hi * .6)  # an even white field must not turn into noise
        out = np.clip((b - lo) / max(hi - lo, 1), 0, 1) * 235
        Image.fromarray(out.astype("u1")).save(part := f"{f}.{threading.get_ident()}.part.png")
        os.replace(part, f + "_raw.png")
    return f + "_raw.png"


def picture(lon, lat, year, box=True):
    f = f"{ROOT}{year}_{lon:.4f}_{lat:.4f}"
    if not os.path.exists(f + ".png"):
        items = fetch(PC + "stac/v1/search", {
            "collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [lon, lat]},
            "datetime": f"{year}-05-01T00:00:00Z/{year}-09-30T23:59:59Z", "limit": 100})["features"]
        items.sort(key=lambda i: i["properties"]["eo:cloud_cover"])
        best = None
        for i in items[:8]:
            scl = window(i["assets"]["SCL"]["href"], lon, lat, WIDE // 2, 1)
            bad = np.isin(scl, (0, 1, 3, 8, 9, 10)).mean()  # empty, shadow, cloud
            if best is None or bad < best[0]:
                best = (bad, i)
            if bad < 0.02:
                break
        a = window(best[1]["assets"]["visual"]["href"], lon, lat, WIDE, [1, 2, 3])
        json.dump(dict(id=best[1]["id"], bad=float(best[0])), open(f + ".json", "w"))
        Image.fromarray(np.moveaxis(a, 0, -1)).save(part := f"{f}.{threading.get_ident()}.part.png")  # two can want the same picture at once
        os.replace(part, f + ".png")
    try:
        best = soften(f, lon, lat)
    except Exception as e:  # the white picture is better than none
        print("soften failed:", repr(e)[:150], flush=True)
        best = f + ".png"
    im = Image.open(best).convert("RGB").resize((768, 768), Image.LANCZOS)
    if box:
        ImageDraw.Draw(im).rectangle([336, 336, 432, 432], outline="yellow", width=2)  # 320 m
    return im


ASK = """These are two satellite pictures of the same place, about 2.5 km wide, 10 m per pixel. The first is from {a}, the second from {b}. The yellow box is 320 m wide.
Question: did {what} appear inside the yellow box, or covering part of it, between the two dates?
Colours can differ because of light, season and crops. Judge the shapes and what the ground is used for. If it was already there in the first picture, answer no.
Answer "unsure" only when the pictures are too cloudy or unclear to tell."""
SCHEMA = {"type": "OBJECT", "properties": {"change": {"type": "STRING", "description": "What changed in the box, in under 12 words"},
          "answer": {"type": "STRING", "enum": ["yes", "no", "unsure"]}}, "required": ["change", "answer"],
          "propertyOrdering": ["change", "answer"]}


def spent():
    return sum(json.load(open(ROOT + f))["cost"] for f in os.listdir(ROOT) if f.startswith("answer_") and f.endswith(".json"))


def judge(lon, lat, what, a=2018, b=2024, ask=ASK, tag="", schema=SCHEMA, near=False, light=False):
    """near shows the middle 1.3 km instead of 2.5 km. light thinks less and sends smaller pictures, for half the price. It was as good
    for the main check, see cheaper_check.py. The other questions were not tested with it."""
    with lock:
        place = places[f"{lon:.4f}_{lat:.4f}"]
    with place:  # two searches can ask about the same place at once
        return _judge(lon, lat, what, a, b, ask, tag, schema, near, light)


def _judge(lon, lat, what, a, b, ask, tag, schema, near, light):
    if (a, b) != (2018, 2024) or ask != ASK:  # the first answers were saved without their years
        tag = f"{tag}{a}-{b}_"
    short = what.replace(" ", "-") if re.fullmatch(r"[ -.0-~]{1,100}", what) else hashlib.md5(what.encode()).hexdigest()  # no slash, and not too long for a file name
    f = f"{ROOT}answer_{MODEL}_{tag}{short}_{lon:.4f}_{lat:.4f}.json"
    if os.path.exists(f):
        return json.load(open(f))
    parts = []
    for y in (a, b):
        buf = io.BytesIO()
        im = picture(lon, lat, y)
        (im.crop((192, 192, 576, 576)).resize((768, 768), Image.LANCZOS) if near else im).save(buf, "PNG")
        parts.append({"inlineData": {"mimeType": "image/png", "data": base64.b64encode(buf.getvalue()).decode()}})
    if bill[0] > MAX_DOLLARS:
        raise RuntimeError("spending cap reached")
    t = time.time()
    r = fetch(f"https://aiplatform.googleapis.com/v1/projects/{PROJECT}/locations/global/publishers/google/models/{MODEL}:generateContent",
              {"contents": [{"role": "user", "parts": parts + [{"text": ask.format(a=a, b=b, what=what)}]}],
               "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema, "temperature": 0,
                                    **(LIGHT if light else {})}},
              {"Authorization": "Bearer " + token("gcp"), "x-goog-user-project": PROJECT})
    u = r["usageMetadata"]
    out = json.loads(r["candidates"][0]["content"]["parts"][-1]["text"])
    out.update(seconds=time.time() - t, cost=u["promptTokenCount"] * PRICE[0]
               + (u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)) * PRICE[1], tokens=u["totalTokenCount"])
    with lock:
        bill[0] += out["cost"]
    with open(f + ".part", "w") as h:
        json.dump(out, h)
    os.replace(f + ".part", f)
    return out


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    S, M = "a solar farm", "a gold mine"
    known = [(-5.4426, 39.2673, S, "yes"), (-1.4323, 37.7656, S, "yes"), (-2.2775, 39.7260, S, "no, reservoir"), (-4.7609, 39.4468, S, "no, crops"),
             (-70.1166, -12.9526, M, "yes"), (-69.2858, -11.1694, M, "no, farm"), (-69.5407, -12.6477, M, "no, river"), (-70.0451, -12.7822, M, "river?")]
    t0 = time.time()
    with ThreadPoolExecutor(8) as ex:
        for k, r in zip(known, ex.map(lambda k: judge(*k[:3]), known)):
            print(k[2], "| expected", k[3], "| got", r)
    print("wall", round(time.time() - t0), "s, total spent $%.4f" % spent())
    sheet = Image.new("RGB", (8 * 300, 600))
    for n, k in enumerate(known):
        for m, y in enumerate((2018, 2024)):
            sheet.paste(picture(k[0], k[1], y).resize((300, 300)), (n * 300, m * 300))
    sheet.save(ROOT + "check.png")
