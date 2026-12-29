"""The town nearest to a point, from GeoNames (CC BY 4.0, credited on the page). Downloads its lists once, 11 MB."""
import io
import os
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


def find(text):
    """The biggest town whose name starts with this."""
    want = text.strip().lower()
    best = max((x for x in lines("cities1000") if want and (x[1].lower().startswith(want) or x[2].lower().startswith(want))),
               key=lambda x: int(x[14] or 0), default=None)
    return best and dict(lat=float(best[4]), lon=float(best[5]))


if __name__ == "__main__":
    assert near(11.83, 109.05, ("VN",))["country"] == "Vietnam"
    assert near(43.07, 11.6)["region"] == "Tuscany" and near(48.86, 2.35)["country"] == "France"
    assert near(-3, -65)["country"] == "Brazil" and near(0, 179.99) == near(0, -179.99)
    assert round(find("cusco")["lat"]) == -14 and find("qqqq") is None and find(" ") is None
    print("all good")
