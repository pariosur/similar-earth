"""What people asked through connected apps, newest first. For the owner: it needs access to the bucket. No names or emails, only a short code per person.
    python change/asked.py            from the bucket
    python change/asked.py FOLDER     from a folder"""
import glob
import json
import subprocess
import sys
import time


def plain(text):  # somebody else wrote it, and a terminal obeys hidden characters
    return "".join(c if c.isprintable() else " " for c in text)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        texts = [open(f).read() for f in glob.glob(sys.argv[1] + "/_asked-*.json")]
    else:
        where = "gs://tierra-ai-similar-earth/searches/_asked-*.json"
        names = subprocess.run(["gcloud", "storage", "ls", where], capture_output=True, text=True).stdout.split()
        texts = [subprocess.run(["gcloud", "storage", "cat", n], capture_output=True, text=True, check=True).stdout for n in names]
    rows = sorted(((a, d["person"]) for d in map(json.loads, texts) for a in d["asked"]), key=lambda x: -x[0]["at"])
    for a, person in rows:
        print(time.strftime("%Y-%m-%d %H:%M", time.localtime(a["at"])), person[1:7], plain(a["app"])[:20].ljust(20), plain(a.get("question") or "opened " + a["search"] + (" " + a["place"] if "place" in a else "")), sep="  ")
    print(f"{len(rows)} requests from {len(texts)} people")
