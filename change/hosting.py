"""Puts Firebase Hosting in front of the pages: it holds the domain and keeps copies close to visitors. Safe to run again.
    python change/hosting.py"""
import json
import subprocess
import time
import urllib.error
import urllib.request

PROJECT, SITE = "tierra-ai", "similar-earth"
CONFIG = {"rewrites": [{"glob": "**", "run": {"serviceId": "similar-earth-search", "region": "us-central1"}}]}
TOKEN = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True, check=True).stdout.strip()


def call(url, body=None, method=None):
    r = urllib.request.Request("https://" + url, None if body is None else json.dumps(body).encode(), method=method,
                               headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json", "x-goog-user-project": PROJECT})
    try:
        return json.loads(urllib.request.urlopen(r, timeout=60).read() or "{}")
    except urllib.error.HTTPError as e:
        return {"error": e.code, "why": json.loads(e.read() or "{}").get("error", {}).get("message", "")}


def must(answer):
    assert "error" not in answer, answer
    return answer


if __name__ == "__main__":
    subprocess.run(["gcloud", "services", "enable", "firebase.googleapis.com", "firebasehosting.googleapis.com", "--project", PROJECT], check=True)
    if "error" in call(f"firebase.googleapis.com/v1beta1/projects/{PROJECT}"):
        must(call(f"firebase.googleapis.com/v1beta1/projects/{PROJECT}:addFirebase", {}))
        while "error" in call(f"firebase.googleapis.com/v1beta1/projects/{PROJECT}"):
            time.sleep(2)
    site = "firebasehosting.googleapis.com/v1beta1/"
    if "error" in call(f"{site}projects/{PROJECT}/sites/{SITE}"):
        must(call(f"{site}projects/{PROJECT}/sites?siteId={SITE}", {}))
    version = must(call(f"{site}sites/{SITE}/versions", {"config": CONFIG}))["name"]
    must(call(f"{site}{version}?updateMask=status", {"status": "FINALIZED"}, "PATCH"))
    must(call(f"{site}sites/{SITE}/releases?versionName={version}", {}))
    print(f"Online at https://{SITE}.web.app")
