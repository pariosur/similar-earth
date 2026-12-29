"""How fast and cheap is a worldwide change search on BigQuery? Usage: bq_speed.py. Made-up numbers, nothing uploaded.
155 million rows = the 10% of the world's 320 m land cells that changed most. One 64-byte value per row holds the change."""
import json
import random
import statistics
import subprocess
import time

P = "--project_id=tierra-ai"
CAP = 0.35 * 2 ** 40  # bytes for the whole script, about $2.20
used = 0


def query(sql, dry=False):
    global used
    a = ["bq", P, "--format=json", "query", "--use_legacy_sql=false", "--nouse_cache", "--maximum_bytes_billed=40000000000", "--max_rows=200"]
    if dry:
        r = subprocess.run(a + ["--dry_run", sql], capture_output=True, text=True)
        return int(json.loads(r.stdout)["statistics"]["totalBytesProcessed"])
    assert used < CAP, "budget reached"
    job = f"change_{int(time.time() * 1000)}_{random.randrange(10**6)}"
    t = time.time()
    r = subprocess.run(a + [f"--job_id={job}", sql], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stdout[-800:] + r.stderr[-800:])
    wall = time.time() - t
    s = json.loads(subprocess.run(["bq", P, "--format=json", "show", "-j", job], capture_output=True, text=True).stdout)["statistics"]
    b = int(s.get("query", {}).get("totalBytesBilled", 0))
    used += b
    return dict(wall=wall, job=(int(s["endTime"]) - int(s["creationTime"])) / 1000, bytes=b, slot_s=int(s.get("totalSlotMs", 0)) / 1000)


subprocess.run(["bq", P, "--location=US", "mk", "-f", "--dataset", "--default_table_expiration=604800", "tierra-ai:change_poc"], check=True)
r = query("""create or replace table change_poc.world cluster by zone as
select a * 15500 + b as id, div(a * 15500 + b, 155000) as zone, sha512(cast(a * 15500 + b as string)) as change
from unnest(generate_array(0, 9999)) a, unnest(generate_array(0, 15499)) b""")
print("made table", r, flush=True)
w = ",".join(f"{random.gauss(0, 1):.6f}" for _ in range(64))
ASK = f"""select id, (select sum((if(c > 127, c - 256, c)) * w[offset(o)]) from unnest(to_code_points(change)) c with offset o) as score
from change_poc.world, (select [{w}] as w) %s order by score desc limit 200"""
for name, where in (("world", ""), ("one continent, 10%", "where zone between 300 and 399")):
    q = ASK % where
    est = query(q, dry=True)
    rs = [query(q) for _ in range(5)]
    b = statistics.median(x["bytes"] for x in rs)
    print(f"{name}: estimate {est / 1e9:.1f} GB, billed {b / 1e9:.1f} GB = ${b / 2 ** 40 * 6.25:.3f}, job seconds {[round(x['job'], 1) for x in rs]}, "
          f"wall {[round(x['wall'], 1) for x in rs]}, slot seconds {round(statistics.median(x['slot_s'] for x in rs))}", flush=True)
# The fast layout: numbers packed into whole-number columns and scored with plain arithmetic.
cols = ",".join(f"cast(concat('0x', to_hex(substr(change, {1 + 8 * i}, 7))) as int64) as c{i}" for i in range(8))
query(f"create or replace table change_poc.packed cluster by zone as select id, zone, {cols} from change_poc.world")
s = "+".join(f"(((c{i} >> {8 * j}) & 255) - 128) * ({random.gauss(0, 1):.5f})" for i in range(8) for j in range(7))
rs = [query(f"select id, {s} as score from change_poc.packed order by score desc limit 200") for _ in range(4)]
print(f"packed: ${rs[0]['bytes'] / 2 ** 40 * 6.25:.3f}, job seconds {[round(x['job'], 1) for x in rs]}")
subprocess.run(["bq", P, "rm", "-r", "-f", "--dataset", "tierra-ai:change_poc"], check=True)
print(f"total billed {used / 1e9:.0f} GB = ${used / 2 ** 40 * 6.25:.2f}")
