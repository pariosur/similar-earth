"""Everything the service remembers, one JSON file each. Names that start with _ are not searches and are never shown to visitors."""
import json
import os
import threading

SAVED = os.environ.get("CHANGE_SAVED", os.path.dirname(os.path.abspath(__file__)) + "/data/searches")
lock = threading.RLock()
os.makedirs(SAVED, exist_ok=True)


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


def drop(name):
    with lock:
        if os.path.exists(f"{SAVED}/{name}.json"):
            os.remove(f"{SAVED}/{name}.json")


def everything():
    names = (f[:-5] for f in os.listdir(SAVED) if f.endswith(".json") and not f.startswith("_"))
    return [d for d in map(load, names) if d]
