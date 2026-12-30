"""The town nearest to a point, from GeoNames (CC BY 4.0, credited on the page). Downloads its lists once, 11 MB."""
import io
import os
import re
import unicodedata
import urllib.request
import zipfile
from functools import cache

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
URL = "https://download.geonames.org/export/dump/"


def lines(name):
    f = f"{HERE}/data/geonames/{name}.txt"
    if not os.path.exists(f):
        os.makedirs(os.path.dirname(f), exist_ok=True)
        zipped = name.startswith("cities")
        raw = urllib.request.urlopen(URL + name + (".zip" if zipped else ".txt"), timeout=60).read()
        with open(f + ".part", "wb") as out:
            out.write(zipfile.ZipFile(io.BytesIO(raw)).read(name + ".txt") if zipped else raw)
        os.replace(f + ".part", f)
    with open(f, encoding="utf-8") as text:
        return [x.rstrip("\n").split("\t") for x in text]


@cache
def towns():
    t = [x for x in lines("cities1000") if x[7] != "PPLX"]  # not the parts of a city
    regions = {r[0]: r[1] for r in lines("admin1CodesASCII")}
    countries = {x[0]: x[4] for x in lines("countryInfo") if len(x) > 4}
    return (np.radians([[float(x[4]), float(x[5])] for x in t]), np.array([x[8] for x in t]),
            [(x[1], regions.get(f"{x[8]}.{x[10]}", ""), countries.get(x[8], x[8])) for x in t])


@cache
def near(lat, lon, countries=()):
    """countries keeps a place by a border in the country that was searched."""
    at, codes, names = towns()
    a, b = np.radians([lat, lon])
    far = np.sin((at[:, 0] - a) / 2) ** 2 + np.cos(a) * np.cos(at[:, 0]) * np.sin((at[:, 1] - b) / 2) ** 2
    if countries and np.isin(codes, countries).any():
        far = np.where(np.isin(codes, countries), far, 9)
    i = int(far.argmin())
    town, region, country = names[i]
    km = 12742 * np.arcsin(np.sqrt(far[i]))
    return dict(name=f"Near {town}" if km < 60 else region or country, region=region, country=country)


def plain(text):
    """São Paulo state, sao paulo: the same."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"\b(the|of|state|province|region|department|governorate|prefecture)\b|[^a-z0-9 ]", " ", text).split())


@cache
def states():
    """Every name of a state or province, with its country, and the name that towns() uses for it."""
    return {(r[0].split(".")[0], plain(n)): r[1] for r in lines("admin1CodesASCII") for n in r[1:3]}


def named(region, countries):
    """The state or province this is, as (country, name). Empty if it is not one, such as the Amazon."""
    return {(c, states()[c, plain(region)]) for c in countries if region and (c, plain(region)) in states()}


def within(points, region, countries):
    """Which points (lon, lat) are in this state. All of them if it is not a state, such as the Amazon: then the caller's rectangle has to do.
    ponytail: goes by the state of the nearest town, like near(), so it can be some km off at a border. Needs real borders to do better."""
    points = np.reshape(points, (-1, 2))
    want = named(region, countries)
    if not want or not len(points):
        return np.ones(len(points), bool)
    at, codes, names = towns()
    p = np.radians(points[:, ::-1])
    close = np.flatnonzero(np.isin(codes, list(countries)) & (at >= p.min(0) - .03).all(1) & (at <= p.max(0) + .03).all(1))  # up to 2 degrees around them
    if not len(close):
        return np.ones(len(points), bool)
    mine = np.array([(codes[i], names[i][1]) in want for i in close])
    out = []
    for q in np.array_split(p, len(p) // 500 + 1):  # in parts, to use little memory
        far = np.sin((at[close, 0] - q[:, :1]) / 2) ** 2 + np.cos(q[:, :1]) * np.cos(at[close, 0]) * np.sin((at[close, 1] - q[:, 1:]) / 2) ** 2
        out.append(mine[far.argmin(1)])
    return np.concatenate(out)


def find(text):
    """The biggest town whose name starts with this."""
    want = text.strip().lower()
    best = max((x for x in lines("cities1000") if want and (x[1].lower().startswith(want) or x[2].lower().startswith(want))),
               key=lambda x: int(x[14] or 0), default=None)
    return best and dict(lat=float(best[4]), lon=float(best[5]))


if __name__ == "__main__":
    spots = [(-77.53, 38.94), (-77.58, 37.66), (-76.78, 39.16), (-76.55, 39.17)]
    assert within(spots, "Virginia", ["US"]).tolist() == [True, True, False, False], "two in Virginia, two in Maryland"
    assert within(spots, "Commonwealth", ["US"]).all() and within(spots, "", []).all() and within(spots, "Virginia", ["ES"]).all(), "not a state there"
    assert within([(-5.98, 37.39), (-3.70, 40.42)], "Andalusia region", ["ES"]).tolist() == [True, False] and len(within([], "Virginia", ["US"])) == 0
    assert all(within([s], "Virginia", ["US"])[0] == (near(s[1], s[0], ("US",))["region"] == "Virginia") for s in spots), "the same state as under the picture"
    assert near(11.83, 109.05, ("VN",))["country"] == "Vietnam"
    assert near(43.07, 11.6)["region"] == "Tuscany" and near(48.86, 2.35)["country"] == "France"
    assert near(-3, -65)["country"] == "Brazil" and near(0, 179.99) == near(0, -179.99)
    assert round(find("cusco")["lat"]) == -14 and find("qqqq") is None and find(" ") is None
    print("all good")
