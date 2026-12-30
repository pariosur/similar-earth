# Similar Earth

[![CI](https://github.com/pariosur/similar-earth/actions/workflows/ci.yml/badge.svg)](https://github.com/pariosur/similar-earth/actions/workflows/ci.yml)

**Describe a change, and see where on Earth it happened.** Ask for "new gold mines in Peru" and get 10 places, each with satellite pictures from 2018 and 2025. It searches 1.4 billion squares of land with [AlphaEarth](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_SATELLITE_EMBEDDING_V1_ANNUAL), Google's satellite model.

**[Try it at similar.earth](https://similar.earth)**

![Three places in 2018 and in 2025: a gold mine in the Peruvian Amazon, a reservoir in Turkey and a solar farm in Spain](docs/before-after.jpg)

The yellow box is the square of land the search found, 320 meters wide.

## Try a saved search

These open at once and need no account:

- [New gold mines in Peru](https://similar.earth/?s=gold-mine-pe)
- [New lithium ponds in Argentina](https://similar.earth/?s=lithium-evaporation-pond-that-was-natural-salt-flat-in-2018-puna-de-atacama-ar)
- [New reservoirs in Turkey](https://similar.earth/?s=newly-flooded-reservoir-behind-a-dam-tr)
- [New solar farms in Andalusia since 2023](https://similar.earth/?s=solar-farm-andalusia-es-since-2023)
- [Places like the rice terraces of Bali](https://similar.earth/?s=like-sidemen-valley-terraces-bali-35f98e99), the second kind of search: it finds places that look alike today

Your first new search is free. After that you sign in with Google and get 3 a day. Every finished search is saved with its own address, and anyone can open it.

## How a search works

```mermaid
flowchart TD
    Q["You ask: new gold mines in Peru"] --> G["Gemini works out what changed and where to look"]
    G --> E["Find up to 5 real examples on OpenStreetMap<br/>and check each one in pictures"]
    E --> B["BigQuery ranks every square in the area<br/>by how much its change looks like the examples"]
    B --> C["Gemini compares the 2018 and 2025 pictures<br/>of the best 20 places"]
    C -- "learn from the right and wrong ones, up to 4 rounds" --> B
    C --> R["10 places, saved with their own address"]
```

AlphaEarth describes each piece of land with 64 numbers a year. We subtract 2018 from 2025 for every square, and what is left describes the change. A forest that became a mine leaves a different mark than a field that became a solar farm, so a few examples are enough to look for more. A new search takes one to three minutes.

## What runs it

| Part | What it does |
|---|---|
| [AlphaEarth embeddings](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_SATELLITE_EMBEDDING_V1_ANNUAL) | Describe the land in 2018 and in 2025 |
| BigQuery | Holds the change of 1.4 billion squares and ranks them. Tables are grouped by country, so a search in Chile reads only Chile |
| Gemini on Vertex AI | Reads the question and checks the pictures |
| Cloud Run and Cloud Tasks | One service for the pages, always on, and one that starts only for new searches |
| Cloud Storage and Firebase Hosting | Keep the saved searches and serve the site |
| React, MapLibre and FastAPI | The page and the service behind it |

## How accurate it is

On December 29, 2026 we ran each search five times in South America, from different examples. An AI model then graded the results from their pictures, mixed with as many random places and without knowing which were which.

| Search | Right | Verdict |
|---|---|---|
| Gold mines | 97 of 100 | Good |
| Solar farms | 83 of 83, but one of the five runs found only 3 places | Good. We also used solar farms to tune the search, so this is not an untouched test |
| Reservoirs in Brazil | 76 of 94 | Below the mark we set before testing, 16 of 20 in four of the five runs |

What to watch for:

- **Nobody has visited these places.** Expect some mistakes.
- **Examples from far away work worse.** Reservoirs in Southeast Asia got 46 of 71 with examples from other parts of the world. One run with local examples got 19 of 20. The app looks for local examples first, and says so when it finds too few.
- **Pictures cannot tell everything.** They show a mine, not which metal it digs, and an orchard, not always which fruit.
- **Dates are approximate.** Filters such as "since 2023" were right for 72% of 120 places.
- **Small things are missed.** The search works in squares of 320 meters.

Every test, with the ones that failed, is in the [build plan](poc/change-search/BUILD_PLAN.md) and the [first report](poc/change-search/REPORT.md).

## Use it from an AI assistant

Similar Earth is also an MCP server, so Claude, ChatGPT and other assistants can open the saved searches, look at the pictures and start new searches. Add this address and sign in with Google. The [connector page](https://similar.earth/?connect) has the steps for each app.

```
https://similar.earth/mcp
```

Your assistant first tells you what a new search will look for, and starts it when you agree. New searches count towards the same 3 a day as on the site. We keep the questions people ask through it, to learn what they need.

## Run your own copy

You need a Google Cloud project with billing, the [gcloud CLI](https://cloud.google.com/sdk/docs/install), Python 3.11 and Node.js 22. Start with South America. It is about a tenth of the world and enough to try everything except "looks like" searches.

**1. Set it up.** Our project is called `tierra-ai`, and the name is written in the code. Replace it with yours:

```bash
git clone https://github.com/pariosur/similar-earth.git && cd similar-earth
grep -rl tierra-ai change poc/change-search/judge.py | xargs perl -pi -e 's/tierra-ai/YOUR-PROJECT/g'

python3.11 -m venv .venv && source .venv/bin/activate
pip install --require-hashes -r change/requirements.txt && pip install shapely

gcloud auth login && gcloud auth application-default login
gcloud services enable bigquery.googleapis.com aiplatform.googleapis.com --project YOUR-PROJECT
```

**2. Load the data.** This reads Google's public AlphaEarth files and writes 173 million squares to BigQuery:

```bash
python change/load.py step
python change/load.py build south_america   # picks up where it stopped
python change/load.py send south_america
python change/load.py small south_america
python change/load.py sample south_america
python change/load.py mapped                # places from OpenStreetMap, to find examples
mkdir -p poc/change-search/data && cp change/data/aef_index.parquet poc/change-search/data/
```

**3. Start it**, then open http://localhost:3000/new.html:

```bash
CHANGE_TABLE=change.south_america CHANGE_FREE=100 uvicorn --app-dir change service:app --port 8090
cd frontend && npm ci && npm run dev        # in a second terminal
```

`CHANGE_FREE` is how many new searches you get without signing in. To let people sign in, make your own Google client ID and set it as `CHANGE_GOOGLE_CLIENT`.

[`change/deploy.sh`](change/deploy.sh) puts it on Cloud Run, and [`change/limits.py`](change/limits.py) sets the spending caps and email alerts. Read both first: they are written for our setup, with our names and limits. The "looks like" table comes from the grid of the [first version](docs/first-version.md), with `change/load_looks.py`.

### What it costs

| | About |
|---|---|
| One new search | About 30 to 55 cents at the prices of January 2027. Big countries cost the most, because BigQuery reads more |
| Opening a saved search | Almost nothing |
| Storing the whole world in BigQuery | $3 a month for 134 GB |
| Loading the whole world | $15 of BigQuery, once |

By default the service stops new searches when they reach $5 in a day. Change it with `CHANGE_DAY_LIMIT`.

## Where things are

- `change/` is the search, the service, the MCP server, the data loading and the deploy scripts
- `frontend/src/next/` is the page
- `poc/change-search/` has the tests, the plan and the picture check that the service uses
- Everything else is the [first version](docs/first-version.md), a world map of places that look alike

## Contributing

Bug reports and pull requests are welcome. A search that gives wrong places is a useful bug report: include its link. Before a pull request, run these. The Python tests spend nothing, but they need two small files that step 2 above makes, `step.json` and `countries.json`:

```bash
python change/test_service.py && python change/test_people.py && python change/test_connector.py
cd frontend && npx eslint src/next && npm run build
```

## Data and licenses

- The AlphaEarth Foundations Satellite Embedding dataset is produced by Google and Google DeepMind, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- The pictures contain modified Copernicus Sentinel data, 2018 to 2025, read from the Microsoft Planetary Computer.
- Example places are © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL, most of them through Overture Maps.
- Place names come from [GeoNames](https://www.geonames.org/), CC BY 4.0, and country borders from Natural Earth.
- Temperatures are ERA5-Land averages for 1991 to 2020, from the Copernicus Climate Change Service.

The code is MIT. See [LICENSE](LICENSE).
