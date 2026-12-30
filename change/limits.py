"""Emails the owner when the site suddenly gets busy or spends more than usual, and caps what Google can charge. Safe to run again: it updates what is there.
    python change/limits.py

What stops spending, from the first to the last:
  the service    5 dollars a day for searches, and 3 new ones a day for each person. See service.py and people.py
  guard.py       takes the site offline when it sends out too much data, checked every 10 minutes
  here           Google pauses Gemini or Cloud Run for the rest of the month, and BigQuery for the rest of the day
Google needs some minutes to notice, so a sudden peak can go a little over."""
import subprocess

from hosting import PROJECT, call, must

GEMINI, RUN = 120, 40  # dollars a month before Google pauses it. When Cloud Run is paused the site is down
ALL = 60  # dollars a month for everything. Only sends emails, at half, all and twice this much
TABLES = 1024 * 1024  # MB that BigQuery may read in a day, about 6 dollars. Google's own limit is 200 times more. Raise it for a day to load the whole world again (2.4 TB)
REQUESTS, GB = 2000, 5  # visits to the service in 10 minutes, and data sent in an hour, before an email
REGION, NAME = "us-central1", "similar-earth-search"
ROBOT = f"{NAME}@{PROJECT}.iam.gserviceaccount.com"
P = f"projects/{PROJECT}"


def sh(*a):
    return subprocess.run(["gcloud", *a, "--project", PROJECT], capture_output=True, text=True, check=True).stdout.strip()


def put(url, items, key, body):
    """Makes it, or updates the one with the same name."""
    old = next((x for x in must(call(url + "?pageSize=100")).get(items, []) if x[key] == body[key]), None)
    host = "/".join(url.split("/")[:2])  # such as monitoring.googleapis.com/v3
    return must(call(f"{host}/{old['name']}", body, "PATCH") if old else call(url, body))


if __name__ == "__main__":
    sh("services", "enable", "billingbudgets.googleapis.com", "cloudbilling.googleapis.com", "cloudscheduler.googleapis.com", "monitoring.googleapis.com", "cloudquotas.googleapis.com")

    # guard.py reads the traffic and can take the site offline
    for role in ("monitoring.viewer", "firebasehosting.admin"):
        sh("projects", "add-iam-policy-binding", PROJECT, f"--member=serviceAccount:{ROBOT}", f"--role=roles/{role}", "--condition=None", "--quiet")
    number = sh("projects", "describe", PROJECT, "--format=value(projectNumber)")
    jobs = f"cloudscheduler.googleapis.com/v1/{P}/locations/{REGION}/jobs"
    put(jobs, "jobs", "name", dict(
        name=f"{P}/locations/{REGION}/jobs/guard", schedule="*/10 * * * *", timeZone="UTC", attemptDeadline="60s",
        httpTarget=dict(uri=f"https://{NAME}-{number}.{REGION}.run.app/guard", httpMethod="POST",
                        oidcToken=dict(serviceAccountEmail=ROBOT, audience=f"https://{NAME}-worker-{number}.{REGION}.run.app"))))

    # emails, to the Google account that runs this
    google = f"monitoring.googleapis.com/v3/{P}/"
    to = put(google + "notificationChannels", "notificationChannels", "displayName", dict(
        type="email", displayName="Owner", labels=dict(email_address=sh("config", "get", "account"))))["name"]

    def alert(name, text, condition, **more):
        put(google + "alertPolicies", "alertPolicies", "displayName", dict(
            displayName=name, combiner="OR", notificationChannels=[to], documentation=dict(content=text, mimeType="text/markdown"),
            conditions=[dict(displayName=name, **condition)], **more))

    def over(metric, seconds, most):
        return dict(conditionThreshold=dict(filter=metric, comparison="COMPARISON_GT", thresholdValue=most, duration="0s", aggregations=[
            dict(alignmentPeriod=f"{seconds}s", perSeriesAligner="ALIGN_SUM", crossSeriesReducer="REDUCE_SUM")]))
    alert("Similar Earth is suddenly busy", f"More than {REQUESTS} requests in 10 minutes. New searches still stop at the daily limit.",
          over(f'metric.type="run.googleapis.com/request_count" resource.type="cloud_run_revision" resource.labels.service_name="{NAME}"', 600, REQUESTS))
    alert("Similar Earth sends a lot of data", f"More than {GB} GB in an hour. The site goes offline by itself at the limit in change/guard.py.",
          over('metric.type="firebasehosting.googleapis.com/network/sent_bytes_count" resource.type="firebase_domain"', 3600, GB * 1e9))
    alert("Similar Earth has something to say", "Half or 80% of the day's money for searches is used, or the site went offline or came back. The log line says which.",
          dict(conditionMatchedLog=dict(filter='resource.type="cloud_run_revision" textPayload:"ALERT "')),
          alertStrategy=dict(notificationRateLimit=dict(period="300s"), autoClose="3600s"))

    # money, in the currency of the billing account
    account = sh("billing", "projects", "describe", PROJECT, "--format=value(billingAccountName)")
    coin = must(call(f"cloudbilling.googleapis.com/v1/{account}"))["currencyCode"]
    rate = must(call(f"cloudbilling.googleapis.com/v1/services/C7E2-9256-1C43/skus?pageSize=1&currencyCode={coin}"))["skus"][0]["pricingInfo"][0]["currencyConversionRate"]
    budgets = f"billingbudgets.googleapis.com/v1/{account}/budgets"

    def budget(name, dollars, rules, service=None, **more):
        put(budgets, "budgets", "displayName", dict(
            displayName=name, amount=dict(specifiedAmount=dict(currencyCode=coin, units=str(round(dollars * rate)))),
            thresholdRules=[dict(thresholdPercent=x) for x in rules], notificationsRule=dict(enableProjectLevelRecipients=True),
            budgetFilter=dict(projects=[f"projects/{number}"], creditTypesTreatment="EXCLUDE_ALL_CREDITS", calendarPeriod="MONTH", **(dict(services=["services/" + service]) if service else {})), **more))
    budget("Similar Earth, everything", ALL, (.5, 1, 2))
    budget("Similar Earth, Gemini cap", GEMINI, (.5, .8, 1), "C7E2-9256-1C43", spendCap=dict(inputState="CONFIGURED"))
    budget("Similar Earth, Cloud Run cap", RUN, (.5, .8, 1), "152E-C115-5142", spendCap=dict(inputState="CONFIGURED"))

    quota = f"cloudquotas.googleapis.com/v1/{P}/locations/global/quotaPreferences"
    must(call(f"{quota}/bigquery-day?allowMissing=true&ignoreSafetyChecks=QUOTA_DECREASE_PERCENTAGE_TOO_HIGH&ignoreSafetyChecks=QUOTA_DECREASE_BELOW_USAGE", dict(
        service="bigquery.googleapis.com", quotaId="QueryUsagePerDay", quotaConfig=dict(preferredValue=str(TABLES))), "PATCH"))
    print("Limits and emails are set")
