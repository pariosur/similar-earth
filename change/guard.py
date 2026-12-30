"""Takes the site offline when it sends out far more data than visitors ever would. Google has no limit of its own for that, and it costs 15 cents a GB.
It comes back by itself the next day (UTC), or the next month if the month was used up. To bring it back sooner, raise DAY or MONTH and deploy."""
import json
import time
import urllib.parse
import urllib.request

import judge

PROJECT, SITE = "tierra-ai", "similar-earth"
DAY, MONTH = 50, 300  # GB. A visit is about 2 MB, so 50 GB is about 25,000 visits
WHY = "guard: too much data"  # how we know it was us, and not the owner, who took it offline
HOSTING = f"https://firebasehosting.googleapis.com/v1beta1/sites/{SITE}/releases"


def call(url, body=None):
    r = urllib.request.Request(url, None if body is None else json.dumps(body).encode(),
                               {"Authorization": "Bearer " + judge.token("gcp"), "Content-Type": "application/json", "x-goog-user-project": PROJECT})
    return json.loads(urllib.request.urlopen(r, timeout=30).read())


def sent(start, now):
    """GB sent to visitors since then."""
    iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))  # noqa: E731
    q = {"filter": 'metric.type="firebasehosting.googleapis.com/network/sent_bytes_count"', "interval.startTime": iso(start), "interval.endTime": iso(now),
         "aggregation.alignmentPeriod": f"{max(int(now - start), 60)}s", "aggregation.perSeriesAligner": "ALIGN_SUM", "aggregation.crossSeriesReducer": "REDUCE_SUM"}
    found = call(f"https://monitoring.googleapis.com/v3/projects/{PROJECT}/timeSeries?" + urllib.parse.urlencode(q))
    return sum(int(p["value"]["int64Value"]) for s in found.get("timeSeries", []) for p in s["points"]) / 1e9


def check():
    now = time.time()
    day = now - now % 86400
    month = day - (time.gmtime(now).tm_mday - 1) * 86400
    today, all_month = sent(day, now), sent(month, now)
    much = today > DAY or all_month > MONTH
    releases = call(HOSTING + "?pageSize=50")["releases"]  # the newest first
    off = releases[0]["type"] == "SITE_DISABLE"
    if much and not off:
        call(HOSTING, {"type": "SITE_DISABLE", "message": WHY})
        print(f"ALERT similar.earth is offline. It sent {today:.0f} GB today and {all_month:.0f} GB this month, over the limit of {DAY} and {MONTH}", flush=True)
        return "off"
    if off and not much and releases[0].get("message") == WHY:
        last = next(r for r in releases if r["type"] == "DEPLOY")
        call(HOSTING + "?versionName=" + last["version"]["name"], {})
        print("ALERT similar.earth is online again", flush=True)
        return "on"
    return f"{today:.2f} GB today, {all_month:.2f} GB this month"
