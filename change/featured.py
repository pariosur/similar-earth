"""The featured maps of the first version of the app, as "looks like" searches. Each keeps its old name as its address, so old links work.

Usage: featured.py [names]    makes the ones that are missing, about 10 cents each
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TITLES = {"avocado": "Places like avocado farms", "glaciers": "Places like glaciers", "wine-grapes": "Places like famous vineyards",
          "volcanic-terrain": "Places like snowy volcanoes", "coffee": "Places like coffee farms", "tropical-beaches": "Places like tropical coasts",
          "mangroves": "Places like mangroves", "desert-regions": "Places like great deserts", "tropical-dry-forest": "Places like tropical dry forest",
          "sugarcane": "Places like sugarcane fields", "cacao": "Places like cacao farms", "macadamia": "Places like macadamia farms",
          "solar-farms": "Places like big solar farms", "wildfire-zones": "Places like wildfire zones"}

if __name__ == "__main__":
    import time
    from concurrent.futures import ThreadPoolExecutor

    import service as V
    maps = json.load(open(ROOT + "/data/layer_references.json"))

    def make(slug):
        t = time.time()
        if not V.load(slug):
            V.looks_any(slug, TITLES[slug], [dict(name=p["label"], lat=p["lat"], lon=p["lng"]) for p in maps[slug]["pins"]])
        while V.load(slug)["status"] == "running":
            time.sleep(1)
        d = V.load(slug)
        print(f"{slug}: {d['status']}, {len(d['places'])} places, {time.time() - t:.0f} s", flush=True)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(make, TITLES))
    print(f"${V.spend(0):.2f} spent today")
