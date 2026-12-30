#!/bin/bash
# Puts the change search on Cloud Run. Run it from the repo root. Safe to run again: it only makes what is missing, then sends the new version.
#   change/deploy.sh          everything
#   change/deploy.sh data     only the saved searches and their pictures
set -euo pipefail
P=tierra-ai R=us-central1 NAME=similar-earth-search BUCKET=gs://tierra-ai-similar-earth
ROBOT=$NAME@$P.iam.gserviceaccount.com QUEUE=projects/$P/locations/$R/queues/searches IMAGE=$R-docker.pkg.dev/$P/similar-earth/search
export CLOUDSDK_CORE_PROJECT=$P
have() { "$@" >/dev/null 2>&1; }

data() { # never accounts, sessions or drafts: those start with _ . Files already online stay as they are
  local d; d=$(mktemp -d)
  python3 - "$d" <<'PY'
import glob, json, os, shutil, sys
out, pictures = sys.argv[1], "poc/change-search/data/judge/"
os.makedirs(out + "/searches"), os.makedirs(out + "/judge")
for f in glob.glob("change/data/searches/[a-z]*.json"):
    d = json.load(open(f))
    if d["status"] == "done":
        shutil.copy(f, out + "/searches")
        for p in d["places"] + d["examples"]:
            for g in glob.glob(f"{pictures}20??_{p['lon']:.4f}_{p['lat']:.4f}*"):
                shutil.copy(g, out + "/judge")
PY
  gcloud storage cp --recursive --no-clobber "$d/searches" "$d/judge" $BUCKET/
  rm -r "$d"
}

if [ "${1:-}" = data ]; then data; exit; fi

gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com cloudtasks.googleapis.com iam.googleapis.com
have gcloud storage buckets describe $BUCKET || gcloud storage buckets create $BUCKET --location=$R --uniform-bucket-level-access --public-access-prevention
have gcloud artifacts repositories describe similar-earth --location=$R || gcloud artifacts repositories create similar-earth --location=$R --repository-format=docker
have gcloud tasks queues describe searches --location=$R || gcloud tasks queues create searches --location=$R --max-concurrent-dispatches=2 --max-attempts=4 --min-backoff=10s

# the account the service runs as. It can use Gemini, read our tables, and use the bucket and the queue. Nothing else
have gcloud iam service-accounts describe $ROBOT || { gcloud iam service-accounts create $NAME --display-name="Similar Earth search"; sleep 10; }
for role in aiplatform.user bigquery.jobUser serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding $P --member=serviceAccount:$ROBOT --role=roles/$role --condition=None --quiet >/dev/null
done
bq --project_id=$P query --use_legacy_sql=false "grant \`roles/bigquery.dataViewer\` on schema \`$P.change\` to 'serviceAccount:$ROBOT'" >/dev/null
gcloud storage buckets add-iam-policy-binding $BUCKET --member=serviceAccount:$ROBOT --role=roles/storage.objectUser >/dev/null
gcloud tasks queues add-iam-policy-binding searches --location=$R --member=serviceAccount:$ROBOT --role=roles/cloudtasks.enqueuer >/dev/null
gcloud iam service-accounts add-iam-policy-binding $ROBOT --member=serviceAccount:$ROBOT --role=roles/iam.serviceAccountUser >/dev/null

data
gcloud auth configure-docker $R-docker.pkg.dev --quiet
docker build --platform linux/amd64 -f change/Dockerfile -t $IMAGE .
docker push $IMAGE

# exactly one copy, always on, so nobody waits for it to start. Never more, because the limits count on it
URL=https://$NAME-$(gcloud projects describe $P --format='value(projectNumber)').$R.run.app
gcloud run deploy $NAME --image=$IMAGE --region=$R --service-account=$ROBOT --allow-unauthenticated \
  --min-instances=1 --max-instances=1 --concurrency=80 --cpu=1 --memory=2Gi --timeout=1800 --cpu-boost \
  --add-volume=name=disk,type=cloud-storage,bucket=${BUCKET#gs://},mount-options="uid=1000;gid=1000" --add-volume-mount=volume=disk,mount-path=/disk \
  --set-env-vars="CHANGE_URL=$URL,CHANGE_QUEUE=$QUEUE,CHANGE_ROBOT=$ROBOT"
echo "Online at $URL. Add that address to the JavaScript origins of the Google client, or sign in will not work there."
