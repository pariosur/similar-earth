"""Does the picture check name things correctly? Runs it on places already graded by eye.

Usage: test_check.py KIND [wide] [FROM]    KIND is reservoir, reservoir_rest, gold or solar. FROM skips that many places
Needs data/out/right_KIND.json, the numbers graded right. Only places the search had shown are used.
"""
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import test_accuracy as T  # first, so that search is the one in this folder
import agent
import judge

LIKE = {"reservoir": ["natural lakes", "seasonal floodplains", "fish farm ponds", "mining tailings dams", "river bends"],
        "reservoir_rest": ["natural lakes", "tailings ponds", "fish farms", "river widenings", "flooded wetlands"]}

if __name__ == "__main__":
    kind, near = sys.argv[1], "wide" not in sys.argv
    skip = next((int(a) for a in sys.argv[2:] if a.isdigit()), 0)
    judge.MAX_DOLLARS = 0.6
    key, right = json.load(open(f"{T.OUT}key_{kind}.json")), set(json.load(open(f"{T.OUT}right_{kind}.json")))
    like = LIKE.get(kind) or agent.understand(T.ASKED[kind])["lookalikes"]
    todo = [i for i, k in enumerate(key) if k["found"]][skip:]
    print(kind, "is not", like)
    with ThreadPoolExecutor(16) as ex:
        says = list(ex.map(lambda i: agent.check(key[i]["lon"], key[i]["lat"], T.CASES[kind][0], like, near), todo))
    yes = [i for i, s in zip(todo, says) if s["answer"] == "yes"]
    ok, good = len(right & set(yes)), len(right & set(todo))
    print(f"{kind}{'' if near else ' wide'}: {len(todo)} places, {good} right. Accepted {len(yes)}, {ok} of them right = {100 * ok / max(len(yes), 1):.0f}%. "
          f"Kept {100 * ok / max(good, 1):.0f}% of the right ones. ${sum(s['cost'] for s in says):.2f}, new ${judge.bill[0]:.2f}")
    print("  right ones lost:", Counter(s["kind"] for i, s in zip(todo, says) if i in right and i not in yes).most_common())
    print("  wrong ones let in:", [(i, s["change"]) for i, s in zip(todo, says) if i not in right and i in yes][:12])
