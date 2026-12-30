"""Everything the service remembers, one JSON file each. Names that start with _ are not searches and are never shown to visitors.

On Cloud Run the folder is a Cloud Storage bucket, set with CHANGE_DISK. Reading a file there takes a while, so what was read is kept in memory.
The pages come from one copy only, which also keeps accounts and limits. Searches run in other copies, which only write the search they were given.
ponytail: more than one copy for the pages needs Firestore."""
import errno
import json
import os
import threading
import time

DISK = os.environ.get("CHANGE_DISK", "")
SAVED = os.environ.get("CHANGE_SAVED", (DISK or os.path.dirname(os.path.abspath(__file__)) + "/data") + "/searches")
kept = {}
listed = dict(at=0, files=[])
lock = threading.RLock()
os.makedirs(SAVED, exist_ok=True)


def load(name):
    text = kept.get(name)
    if text is None:
        for left in range(9, -1, -1):
            try:
                with open(f"{SAVED}/{name}.json") as f:
                    text = f.read()
                break
            except FileNotFoundError:
                return None
            except OSError as e:  # in a bucket, another copy replaced it while we were reading
                if e.errno != errno.ESTALE or not left:
                    raise
                time.sleep(.05)
        keep(name, text)
    return json.loads(text)


def keep(name, text):
    if DISK and '"status": "running"' not in text and not name.startswith("_spent"):  # those two change in other copies
        kept[name] = text
    else:
        kept.pop(name, None)


def save(name, doc):
    with lock:
        text = json.dumps(doc, ensure_ascii=False)
        part = "" if DISK else ".part"  # a bucket shows the new file only once it is complete, a laptop needs this step
        with open(f"{SAVED}/{name}.json{part}", "w") as f:
            f.write(text)
        os.replace(f"{SAVED}/{name}.json{part}", f"{SAVED}/{name}.json")
        keep(name, text)
        if name + ".json" not in listed["files"]:
            listed["at"] = 0


def drop(name):
    with lock:
        kept.pop(name, None)
        if os.path.exists(f"{SAVED}/{name}.json"):
            os.remove(f"{SAVED}/{name}.json")


def files():
    """What is in the folder. Google charges for every look at a bucket, so it looks at most once in 5 seconds."""
    with lock:
        if time.time() - listed["at"] > 5:
            listed.update(at=time.time(), files=[f for f in os.listdir(SAVED) if f.endswith(".json")])
        return listed["files"]


def running(d):
    """A search that has not moved for an hour was cut off. It must not block new ones forever."""
    return d["status"] == "running" and d["updated"] > time.time() - 3600


def everything():
    names = (f[:-5] for f in files() if not f.startswith("_"))
    return [d for d in map(load, names) if d]
