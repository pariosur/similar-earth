"""What people asked on the page and through connected apps, one visit after the other, newest first. For the owner: it needs access to the bucket.
No names or emails, only a short code for people who are signed in.
    python change/asked.py            from the bucket
    python change/asked.py FOLDER     from a folder"""
import glob
import json
import subprocess
import sys
import tempfile
import time


def plain(x):  # somebody else wrote it, and a terminal obeys hidden characters
    return "".join(c if c.isprintable() else " " for c in str(x))


def words(d):
    """One side of a step, in one line."""
    d = dict(d)
    main = d.pop("question", "") or d.pop("message", "") or d.pop("title", "")
    return plain(" ".join([main, *(f"[{k}: {', '.join(map(str, v)) if isinstance(v, list) else v if isinstance(v, (str, int, float)) else '...'}]" for k, v in d.items())]))[:300]


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
    if len(sys.argv) < 2:
        for kind in ("_asked", "_talk"):  # there may be none yet
            subprocess.run(["gcloud", "storage", "cp", f"gs://tierra-ai-similar-earth/searches/{kind}-*.json", folder], capture_output=True)
    visits = []
    for f in glob.glob(folder + "/_asked-*.json") + glob.glob(folder + "/_talk-*.json"):
        d = json.load(open(f))
        steps = [(x["at"], x["asked"], x["said"]) for x in d.get("talk", [])]
        steps += [(x["at"], {k: v for k, v in x.items() if k not in ("at", "said")}, x.get("said", {})) for x in d.get("asked", [])]
        if steps:
            visits.append((steps, d["person"][1:7] or "not signed in", "the page" if "talk" in d else "an app"))
    for steps, person, place in sorted(visits, key=lambda v: -v[0][-1][0]):
        print(f"\n{time.strftime('%Y-%m-%d', time.localtime(steps[0][0]))}  {person}, on {place}")
        for at, asked, said in steps:
            print(time.strftime("  %H:%M", time.localtime(at)), " they:", words(asked))
            if said:
                print("          we:", words(said))
    print(f"\n{len(visits)} visits")
