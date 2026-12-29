# Change search: build plan

## In short

A person types a change, such as "new gold mines in Peru". The app shows about 20 places where that happened between 2018 and 2025, each with a before and after picture. People can also ask for a later start, such as "since 2021", and get approximate dates.

```text
Question
  → Agent works out what and where. It asks one question only if it must.
  → Saved before? Show the saved results.
  → Agent finds about 5 real examples on the web, and each one is checked in pictures
  → BigQuery finds places whose AlphaEarth numbers changed the same way
  → Gemini checks 20 places. Yes and no answers improve the search. Up to 4 rounds.
  → 20 checked places, saved for the next person
```

The app covers the whole world at launch. South America is loaded first, only as a check on accuracy before paying the time and money to load the rest. The build has six phases. Phases 1 and 2 test the parts that are still unproven, and each has a pass mark. If one fails, stop and talk to Pablo before building further.

**For Pablo to confirm**

1. Hosting the change search service on Google Cloud Run. Only the new search runs there. The current app stays on its server.
2. 3 new searches a day for people who are signed in.

**Agreed**

- A limit of $5 a day on new searches.
- One free new search per visitor, then they need an account.
- "Since 2021" as an approximate filter, with a notice about its accuracy.
- A notice on every list that some results will be wrong.

**What a visitor sees**

| Time | New search: "new solar farms in Chile" |
|---|---|
| A few seconds | The agent says what it is looking for, or asks one question |
| Up to 2 minutes | The example places appear as they pass the picture check |
| About 30 seconds later | The first checked results |
| 1 to 2 minutes more | The list improves until it holds up to 20 checked places |

Someone who asks the same thing later sees the finished list at once. These times are estimates until phase 1 and phase 3 measure them.

**What it costs**

| | Cost | When you pay |
|---|---|---|
| Storing the world's change numbers | about $2.50 a month | Always |
| A new search | about $0.30 to $0.65 now, $0.60 to $0.95 from January 1, 2027 | Only when someone runs one |
| A later start year, such as "since 2021" | up to $0.15 more now, $0.30 from January 1, 2027 | Only when someone asks for it |
| Opening a saved search | Close to nothing | |
| Daily limit | $5 a day, so at most about $150 a month | Only if the limit is reached every day |

Storage is cheap because we keep numbers, not pictures: 1.5 billion squares at 72 bytes each is about 110 GB. Pictures come from a free public archive when a search needs them, and only the ones used are saved.

## What the tests showed

Everything below comes from two regions: Madre de Dios in Peru (gold mines) and central and southern Spain (solar farms). Squares are 320 m. Results closer than 5 km count as one place.

| Question | Answer | Script |
|---|---|---|
| Is one example enough? | No. At 320 m one example gives about 6 or 7 right in the first 10, and it varies a lot with the example. | `search.py` |
| Does the recipe tuned on mines work for solar? | Not alone. 18 of 50 right, and the pass mark was 35. | `second_case.py` |
| Does learning from checked results fix it? | Yes. From 5 examples and 4 rounds of 20 checks, solar went from 17.5 to 28 of 50, and mines from 34 to 43. | `loop.py` |
| Can an agent find its own examples? | Yes, for solar in Spain. It returned 25 places in 8 minutes: 21 are on the solar map and 3 more are clearly solar in the pictures. | `agent_case.py` |
| Can Gemini do the checking? | Yes. It did as well as the map. Mines: 20 of 20 right in all 5 runs. Solar: about 18 of 20 after looking at the pictures. | `gemini_loop.py`, `judge.py` |
| Is BigQuery fast enough? | Yes, once the numbers are packed 7 to a column. 155 million rows took 0.7 seconds. The first layout took 15 seconds. | `bq_speed.py` |

### Can a cheaper model do the checking?

Same places and pictures, graded against the maps. The mark was set first: within 3 points of Flash in both regions.

| Model | Spain | Peru | Cost per 100 checks |
|---|---|---|---|
| Gemini 3.8 Flash | 75.0% | 91.6% | $0.29, doubling on January 1 |
| Gemini 3.5 Flash-Lite | 75.0% | 87.3% | about $0.08, price to be confirmed |
| Gemini 3.1 Flash-Lite | 73.1% | 84.4% | $0.06 |

The Spain scores look low because the solar map misses real farms. Both Lite models fail in Peru: they call forest clearings mines. In the full loop with 3.5 Flash-Lite, 4 of the 5 Peru starts still ended well, but one was led astray and ended with 8 of 20 right. Use Flash. As part of phase 1, try Lite again with the look-alikes named in the question ("a farm clearing is not a mine"). If cost becomes a problem later, test a decision model such as Jev, which answers yes or no without writing text.

### Can a search start from a later year, such as "since 2021"?

Yes, as an approximate filter. Pablo accepted the 70% result of the picture check for the first version, although it missed the mark. Two ways were tried, both graded against the years in the maps, with a mark of 80% set first.

| Way | Spain, solar | Peru, mines | Script |
|---|---|---|---|
| Find the year from the AlphaEarth numbers of each year, right or one year off | 53% | 65% | `year_test.py` |
| Ask Gemini if it was already there in a 2020 picture | 73% | 70% | `since_test.py` |

The maps are a weak judge here. By eye, roughly half of the 16 Spain disagreements in the second test look like wrong dates in the solar map, and several Peru places show no clear mine in the box. That check was not blind, so both results still count as fails. In a sample that was half older places, 79% of the places kept in Spain and 64% in Peru were really new since 2021.

How the app does it:

1. Search 2018 to 2025 as usual. The learning rounds ignore the start year, so an older mine still counts as a good example.
2. For "since 2021", show Gemini the 2020 and 2025 pictures of each place with a "yes", best first, and ask if it was already there. Stop at 20 places kept or 40 checked. This uses the prompt in `since_test.py`.
3. Hide the ones already there, behind a "Show 12 that look older" link. Nothing is thrown away, since the check is wrong about 3 times in 10.
4. Label the list "approximately since 2021", and use the 2020 picture as the "before" on each card, so people can judge for themselves.

At $0.0038 a check this adds up to $0.15 to a search, or $0.30 from January 1, 2027. Changes that were undone by 2025, such as a lake that dried up and refilled, are not found. If that matters later, a separate 2021 to 2025 table costs about $2.50 a month more.

### What the tests do not cover

- These tests compared 2018 with 2024, because the solar map stops in mid 2024. The app uses 2025. One earlier mining run with 2025, at 640 m, scored a little higher than 2024, but the full flow has not been run with 2025.
- The agent in the test was Claude with web search and OpenStreetMap, not Gemini. Phase 1 repeats it with Gemini.
- The agent was only tried on solar farms. The Peru runs started from the mining map.
- The learning rounds ran in one half of a region and were graded in the other half. The app searches and learns in the same area.
- The solar results were checked by eye by the same agent that ran the test, and it knew what the map said. Phase 2 uses a blind check.
- "Since" was only tested for 2021, on mines and solar farms.
- BigQuery ran on made-up numbers.
- Gemini said "solar farm" at 46 places the map does not have. Most look right. Some are wrong, including a quarry and some greenhouses.

## Decisions

| Decision | Choice | Why |
|---|---|---|
| Area | The world, with South America loaded first | Accuracy has only been tested in two regions. One continent with a mining map and a solar map to grade against is a cheap way to find problems early. |
| Years | One table, 2018 to 2025. Later start years, such as "since 2021", are an approximate filter on the results. | 2025 is the newest AlphaEarth year. Each pair of years needs its own table, and a table for every start year would cost about $17.50 a month. |
| Square size | 320 m | It matched 80 m once look-alikes were removed, with 16 times less data. |
| What is stored | Every land square, plus a small copy with the 10% that changed most | The full table serves any search with a place in it, and reads only those countries. The small copy serves "anywhere in the world" searches, which would cost about $0.63 per round on the full table. |
| Where it runs | Only the new change search: a Python service on Cloud Run, with Firestore for saved searches and accounts | Costs close to nothing when idle, needs no key file on the server, and does not touch the current app. |
| Models | Gemini for the agent, Gemini 3.8 Flash for the checks | Flash passed the checking test. Flash-Lite did not. The comparison is above. |
| Accounts | One new search without an account, then sign in with Google. Saved searches are open to everyone. | New searches cost money. Reading saved ones does not, and they are what people will share. |
| Current app | Stays as it is | Change search is a new tab. The heatmaps and place search keep working. |

## Rules for whoever builds this

- Work on a branch. Do not push, deploy or touch the production server without asking.
- `README.md` has an uncommitted change and `scripts/SEARCH_DATA.md` is untracked. Leave both alone and stage files by explicit path.
- Commits use an imperative subject and are authored by Pablo alone, with no AI attribution. The repo is public, so keep out keys, server addresses and personal details.
- Google Cloud project: `tierra-ai`. Use `gcloud auth application-default login` locally and the service's own identity on Cloud Run. Never create a key file.
- Ask before any step expected to cost more than $10. Put a byte limit on every BigQuery query and a dollar limit in every script that calls Gemini.
- Fix the pass marks before running a test, and do not tune after seeing results. If a mark has to change, record it.
- Keep it small. Reuse the scripts in this folder. Leave one runnable check behind for each piece of logic.

## Phase 1: can Gemini find the examples?

This is the biggest open risk, and it is cheap to test. It needs no new infrastructure.

Build `change/agent.py`, which takes a question and returns:

```json
{"what": "a solar farm", "title": "New solar farms", "area": ["Chile"], "since": 2018, "ask": null,
 "examples": [{"name": "", "lat": 0, "lon": 0, "built": "2021", "source": "https://..."}],
 "lookalikes": [{"name": "", "what": "reservoir", "lat": 0, "lon": 0, "source": "https://..."}]}
```

How it finds places:

1. Google Search grounding for names and dates.
2. OpenStreetMap for exact coordinates. In the Spain test, news and company pages gave dates but only named the town. OpenStreetMap gave every usable solar coordinate.
3. `judge.py` checks every candidate in the 2018 and 2025 pictures. Only a "yes" becomes an example.
4. Stop at 5 checked examples, or after 2 minutes.

Whether search grounding can be combined with custom tools or a fixed answer format in one Gemini call is unchecked. If it cannot, make two calls: one to search, one to shape the answer.

When to ask the person a question: only when different answers would lead to different searches. One question at most, with 2 to 4 options to click. If there is a sensible default, use it and say so.

| Question | What the agent does |
|---|---|
| New gold mines in Peru | Searches |
| New gold mines | Searches the whole world and says so |
| New gold mines in Peru since 2021 | Searches, then filters by the 2020 pictures |
| New mines | Asks whether they mean gold mines or any mine |
| New coffee shops | Explains that they are too small to see |

Test it on three questions: new solar farms in Spain, new gold mines in Peru, and new reservoirs in Brazil. The agent never sees the grading maps. Grade the first two with the maps plus pictures, and the third with pictures.

**Pass:** for each question, at least 5 examples survive the picture check, at least 8 in 10 of those are right, and it takes under 2 minutes.

Also run the Flash-Lite check again with the look-alikes named in the question. This does not affect the pass mark.

**If it fails:** try a stronger Gemini model. If that fails too, start each common change from a prepared list of examples, and use the web only for the rest.

## Phase 2: load the data and check accuracy

### Load

Build `change/load.py` from `prep.py`.

- About 3,650 AlphaEarth files per year cover the continent, across 16 map zones. Read the 320 m overview of each file for 2018 and 2025. Each read is about 4 MB. At the speed seen in the Spain download this takes roughly 15 to 30 minutes.
- Keep a square only if its centre lies inside its own 6-degree zone, so that overlapping zones do not store it twice. Drop squares that are masked in either year or that are not land.
- For each square: convert both years, scale each to unit length, subtract 2018 from 2025, and store the 64 differences as 8-bit values. Use one step size for every number, taken from the 99.99th percentile, and save it beside the table. Testing showed no loss from this.

| Column | Type | Use |
|---|---|---|
| `id` | INT64 | Zone, row and column. Latitude and longitude come from it. |
| `country` | INT64 | From Natural Earth, as in `scripts/build_search_metadata.py`. The table is clustered on it. |
| `block` | INT64 | The 5 km block the square falls in |
| `c0` to `c7` | INT64 | 8 numbers in each, one byte per number, stored as value + 128 |

Expected size: 12.5 GB for `id` and the numbers, a little more with the other two columns. Storage is well under $1 a month.

### Search

The score is a weighted sum written as plain arithmetic, which is what made it fast:

```sql
select block, array_agg(struct(id, score, c0, c1, c2, c3, c4, c5, c6, c7) order by score desc limit 1)[offset(0)].*
from (select *, (((c0 >> 0) & 255) - 128) * w0 + (((c0 >> 8) & 255) - 128) * w1 + ... as score
      from change.south_america where country in (...))
group by block
```

Take the best 1,000 blocks, then pick places more than 5 km apart in Python. The speed test used a plain `order by score limit 200` and 7 numbers per column, so time this version again. Grouping by block matters because one large mine covers thousands of squares.

The weights come from `fit()` in `loop.py`: a linear rule between the good and the bad examples. The rule starts from the 5 examples and 20 random squares drawn from the 10% that changed most.

### Check

1. **Same answers.** Run a fixed rule over Madre de Dios in BigQuery and locally. At least 48 of the top 50 must match.
2. **Speed.** A whole-continent search finishes in under 3 seconds.
3. **Accuracy.** Run the full flow for new gold mines in the Amazon basin, new solar farms in South America, and new reservoirs in Brazil. Use 5 starts each, with examples from a different country than the one searched in at least 2 of the 5. Grade the top 20 with the maps where they exist, and with a blind picture check: mix the results with the same number of random changed places and judge them without knowing which is which.

**Pass:** at least 16 of 20 right in 4 of the 5 starts, for each of the three changes.

**If examples from another country do much worse:** keep the search, but have the agent prefer examples from the area being searched.

### Then load the world

Only after the check passes. The same script runs on about 34,000 files per year, roughly 2 to 4 hours at the same speed. Expect about 1.5 billion rows and 110 GB, which costs about $2.50 a month to store at $0.023 per GiB, and about a third less for tables left unchanged for 90 days. Cluster by country so a search in Spain reads only Spain.

Also build the small copy with the 10% that changed most, for searches with no place in them. Take the 10% within each country, not across the world. Otherwise places that change every year, such as cropland, could crowd out the rest. In testing that cut dropped about 1 in 10 mine squares and 1 in 4 solar farm squares, so the page should suggest narrowing to a country for a fuller list.

Check solar farms again in three places unlike the ones tested, such as India, the United States and Egypt, with the same pass mark.

Grading maps: Amazon Mining Watch covers the Amazon basin only. Global Renewables Watch covers solar worldwide to mid 2024, so solar farms built after that will look like mistakes. Both maps also miss real sites. Check the "wrong" ones by eye.

## Phase 3: the service

A small FastAPI service in `change/`, on Cloud Run, scaling to zero.

| Call | What it does |
|---|---|
| `POST /changes` | Takes a question. Returns a saved search, a question back, or a new search id. |
| `GET /changes/{id}` | Current step, examples, results so far. The page asks every 2 seconds. |
| `GET /changes` | Saved searches for the home page |
| `POST /changes/{id}/flag` | "This isn't a mine" |
| `GET /pictures/{id}/{year}` | A before or after picture, from Cloud Storage |

A search takes minutes, so it runs as a Cloud Task. Tasks can run for up to 30 minutes, and progress is written to Firestore after each step. A closed browser tab does not lose the search. A task can be retried, so every step must check what is already saved before it spends money.

The learning rounds, from `gemini_loop.py`:

1. Score, take the best 20 places not yet checked, and send them to Gemini in parallel.
2. "Yes" places join the good examples, "no" places join the bad ones, and "unsure" places are left out.
3. Fit again. Stop after 4 rounds, or earlier when 18 of 20 in a round are "yes".
4. The final list is the best 20 places with a "yes". If there are fewer, show fewer.

Expected time for the rounds: 1 to 2 minutes. Fetching two new pictures took about 8 seconds and a Gemini answer about 4 seconds. The slowest round in the test took 28 seconds, with several searches running at once.

Show the first round's "yes" places straight away and let the list improve while the person looks around.

Pictures come from Sentinel-2 through the Microsoft Planetary Computer, using the clearest May to September scene of each year. That season suited Peru and Spain. It is winter in the far south, so pick the clearest, greenest months by region before loading the world. Show "Contains modified Copernicus Sentinel data 2018 and 2025" with every picture. Do not use the EOX pictures from the first report, because their licence is non-commercial.

## Phase 4: the page

A new "What changed" tab beside "Find places", opened by default once phase 6 is done. It follows the patterns in `NaturalSearch.tsx` and `SidePanel.tsx`.

- **Start:** a text box, a few example questions, and saved searches.
- **Sign in:** asked for only when someone starts a second new search. Keep what they typed, and run it as soon as they are signed in.
- **Question back:** one line and 2 to 4 buttons, only when needed.
- **Working:** live steps in plain words. "Found 5 solar farms to learn from", "Checked 40 places, 26 look right".
- **Examples:** shown with their pictures and sources. The person can remove a wrong one. The search does not wait for this.
- **Results:** up to 20 cards, each with a before and after slider, the place name, one line from Gemini about what changed, and a "Not a solar farm" button. Each card is a pin on the map.
- **Later start year:** results that look older sit behind one link, and the list says "approximately since 2021".
- **Empty or failed:** say what happened and what to try. "We found 6 places in Uruguay. Search nearby countries too?"

Tell people plainly that the app makes mistakes. This matters most for gold mining, where a wrong label could accuse someone. Show these lines next to the results, not only on an about page:

- Every result list, including saved and shared ones: "Found by AI from satellite data. Some results will be wrong. Nobody has checked these places on the ground."
- Lists with a later start year, as well: "Dates are approximate, with above 70% accuracy in our tests."

The 70% is from `since_test.py`: 86 of 120 places right, or 72%. It covers dates only, not whether the change is real. Update the line if a later test gives a different number.

It must work on a phone, by keyboard and with a screen reader. The slider needs a plain "2018 / 2025" switch as well.

## Phase 5: the knowledge base

Every finished search is saved and helps the next one.

```text
changes/{id}
  what, title, area          "a solar farm", "New solar farms in Chile", ["Chile"]
  status, step, updated
  examples[]                 place, pictures, source, checked
  checks[]                   place, yes / no / unsure, what changed
  rule                       the 64 weights
  results[]                  the final places
  views, flags
```

- **Same change, same area:** show the saved results at once.
- **Same change, same area, later start year:** filter the saved results. Save each "already there" answer with its year, so it is only paid for once.
- **Same change, new area:** skip the web research. Start from the saved examples and checks.
- **Matching:** give the agent the list of saved changes and let it pick one or none. That is enough for a few hundred. Use embeddings if the list outgrows it.
- **Quality:** only save examples and results with a "yes" from the picture check. After 2 flags from different visitors, hide a result until it is checked again.
- **Privacy:** the public page shows the cleaned-up title, never the raw question or who asked. Say so before the first search. The link between an account and its searches is private and only feeds that person's "My searches" list.

Before launch, run 10 to 15 searches ourselves so the home page is not empty and common questions are instant.

## Phase 6: accounts, limits and launch

Estimated cost of one new search, before web research:

| Part | Now | From January 1, 2027 |
|---|---|---|
| 5 BigQuery searches: one country, or the world on the small copy | up to $0.35 | up to $0.35 |
| About 100 Gemini Flash checks | $0.29 | $0.57 |
| **Total** | **about $0.30 to $0.65** | **about $0.60 to $0.95** |
| Only for a later start year: up to 40 more checks | up to $0.15 | up to $0.30 |

Most countries cost a few cents or less for the BigQuery part. Stopping early cuts both. Saved searches cost almost nothing. The first 1 TiB of BigQuery searching each month is free, which covers roughly 18 worldwide searches or many more in single countries. Web research adds Google Search queries, listed at 5,000 free a month and then $14 per 1,000.

### Accounts

Use Firebase Authentication with Google sign-in. There are no passwords to store. It is free up to 50,000 active users a month, and hidden visitor accounts count towards that.

| Who | New searches | Saved searches |
|---|---|---|
| Visitor without an account | 1 in total | Open to all |
| Signed-in user | Suggested: 3 a day | Open to all, plus "My searches" |

- Give a visitor a hidden anonymous account when they start their first new search, not on every page view. When they sign in, link it so that search moves into their account.
- A question that matches a saved search does not use up the free one. Neither does a search that fails.
- Clearing cookies or using a private window gives a fresh visitor. Also limit new searches without an account to 3 a day per network address, so an office or school is not blocked after one. The daily spending limit covers the rest.
- The service checks sign-in and limits itself. The page only shows them.
- Store the account id, email and name, and nothing else. Add a short privacy page and a way to delete the account before launch.

### Limits

New searches cost money, so limits come before launch:

- A daily spending limit kept by the service in Firestore. $5 a day, which is about 5 to 8 new searches at January prices and at most about $150 a month. When it is reached, saved searches still work and the page says so.
- One running search at a time per person, on top of the account limits above.
- A maximum number of bytes on every query, and a maximum number of Gemini calls per search.
- A Google Cloud budget alert. It sends an email but does not stop spending, so it is only a backup.

Launch steps, each needing Pablo's go-ahead: deploy the service, load the starter searches, deploy the page with the new tab hidden, test it live, then make it visible.

**Done when:** a visitor can ask for a new change anywhere on land and get checked results without help, a repeat question loads in under 2 seconds, the free search, sign-in and spending limits have been seen to work, and the phase 2 accuracy marks still hold on the live service.

## Not in the first version

- An earlier end year, such as "2018 to 2021", and changes that were later undone.
- Comments and alerts.
- Moving the current app off its server.

## Order of work

| Phase | Depends on | Result |
|---|---|---|
| 1. Agent test | Nothing | Pass or fail on the biggest risk |
| 2. Load and accuracy | Phase 1 passing | South America checked, then the world loaded |
| 3. Service | Phase 2 passing | A search that works from the command line |
| 4. Page | Phase 3 | A search that works in the browser |
| 5. Knowledge base | Phase 3. Can run alongside phase 4. | Instant repeats and a home page |
| 6. Accounts, limits and launch | All of the above | Live on similar.earth |

## Sources

- AlphaEarth Foundations Satellite Embedding, Google and Google DeepMind, CC BY 4.0
- Amazon Mining Watch, CC BY 4.0
- [Global Renewables Watch](https://github.com/microsoft/global-renewables-watch), MIT
- Copernicus Sentinel-2, through the Microsoft Planetary Computer
- [Gemini pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing), [BigQuery pricing](https://cloud.google.com/bigquery/pricing), [Firebase pricing](https://firebase.google.com/pricing), [Cloud Tasks limits](https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks), [BigQuery operators](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/operators), read in December 2026
