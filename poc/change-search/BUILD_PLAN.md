# Change search: build plan

## In short

A person types a change, such as "new gold mines in Peru". The app shows 10 places where that happened between 2018 and 2025, or up to 20 if they ask for more. Each has a before and after picture. People can also ask for a later start, such as "since 2021", and get approximate dates.

```text
Question
  → Agent works out what and where. It asks one question only if it must.
  → Saved before? Show the saved results.
  → Agent finds up to 5 real examples on OpenStreetMap, and each one is checked in pictures
  → BigQuery finds places whose AlphaEarth numbers changed the same way
  → Gemini checks 20 places. Yes and no answers improve the search. Up to 4 rounds.
  → 20 checked places, saved for the next person
```

The new design replaces today's page. One box takes any question, and the agent decides if it is about places that **look like** something or places that **changed like** something. Results are a grid of pictures. The heatmaps, the tabs and "Create" go away.

The app covers the whole world at launch. South America is loaded first, only as a check on accuracy before paying the time and money to load the rest. The build has six phases up to launch, and a seventh right after it that opens the search to other developers and AI assistants. Phases 1 and 2 test the parts that are still unproven, and each has a pass mark. If one fails, stop and talk to Pablo before building further.

**Agreed**

- New searches run on Google Cloud Run. Opening the page or a saved search does not touch it.
- A limit of $5 a day on new searches.
- One free new search per visitor, then they need an account.
- "Since 2021" as an approximate filter, with a notice about its accuracy.
- A notice on every list that some results will be wrong.
- A public API and an MCP connector as the first step after launch.

**Suggested, not yet confirmed**

- 3 new searches a day for people who are signed in.
- API and connector keys can use at most half of the $5 a day.

**What a visitor sees**

| Time | New search: "new solar farms in Chile" |
|---|---|
| A few seconds | The agent says what it is looking for, or asks one question |
| Up to 2 minutes | The example places appear as they pass the picture check |
| About 30 seconds later | The first checked results |
| 1 to 2 minutes more | The first 10 checked places are ready. "Show more" goes up to 20 |

Someone who asks the same thing later sees the finished list at once. These times are estimates until phase 1 and phase 3 measure them.

**What it costs**

| | Cost | When you pay |
|---|---|---|
| Storing the world's change numbers | about $2.50 a month | Always |
| A new search | about $0.30 to $0.65 now, $0.60 to $0.95 from January 1, 2027 | Only when someone runs one |
| A later start year, such as "since 2021" | up to $0.15 more now, $0.30 from January 1, 2027 | Only when someone asks for it |
| A "looks like" search | about 2 cents, and 10 cents a month to store its table | Only when someone runs one |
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

**Tested again on December 30, 2026**, with the look-alikes named, on 225 places graded before (`cheaper_check.py`). The pass mark was fixed first: at most 3 points fewer right calls on each set. Prices are the ones from January 2027, for one check.

| Setup | Graded by eye, 125 places | Graded with maps, 100 places | Cost | Result |
|---|---|---|---|---|
| Gemini 3.8 Flash, in use | 92.0% | 86.0% | $0.0069 | |
| The same, less thinking | 95.2% | 86.0% | $0.0051 | Pass |
| The same, less thinking and smaller pictures | 93.6% | 88.0% | $0.0034 | Pass |
| Gemini 3.5 Flash-Lite | 88.8% | 76.0% | $0.0010 | Fail |
| Gemini 3.5 Flash-Lite, more thinking | 94.4% | 76.0% | $0.0017 | Fail |
| Gemini Decision 2 | 71.2% | 78.0% | $0.0003 | Fail |

Decision 2 as a first filter before Flash passes too, but at a limit that is safe it only throws out 13% of the places, so it saves little. The date check and the "looks like" comparison were not tested.

The main check uses less thinking and smaller pictures since then. One real search, new data centers in Virginia: 8 places, 200 seconds, $0.52 at January prices. 89 picture checks cost $0.31 and BigQuery $0.20. The old setup accepted 7 of the 8 places too. Three of the 8 are in Maryland, because a region is searched as a rectangle.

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

### Does anyone else do this?

A quick search found two close tools. Earth Index finds places that look like an example you pick. Queryable Earth, a demo by Element 84, added change detection. No tool turned up that takes a typed question about a change and returns checked places. Neither app was opened, so look at both before claiming to be first.

## Decisions

| Decision | Choice | Why |
|---|---|---|
| Area | The world, with South America loaded first | Accuracy has only been tested in two regions. One continent with a mining map and a solar map to grade against is a cheap way to find problems early. |
| Years | One table, 2018 to 2025. Later start years, such as "since 2021", are an approximate filter on the results. | 2025 is the newest AlphaEarth year. Each pair of years needs its own table, and a table for every start year would cost about $17.50 a month. |
| Square size | 320 m | It matched 80 m once look-alikes were removed, with 16 times less data. |
| What is stored | Every land square, plus a small copy with the 10% that changed most | The full table serves any search with a place in it, and reads only those countries. The small copy serves "anywhere in the world" searches, which would cost about $0.63 per round on the full table. |
| Where it runs | The page stays on the current server. New searches run in a Python service on Cloud Run, with one Cloud Storage bucket as its disk for searches, pictures and accounts. Firestore is not needed while there is one copy of the service. | Costs close to nothing when idle and needs no key file on the server. The page reads saved searches straight from the files, so nobody waits for a service to start just to look around. |
| Models | Gemini for the agent, Gemini 3.8 Flash for the checks | Flash passed the checking test. Flash-Lite did not. The comparison is above. |
| Accounts | One new search without an account, then sign in with Google. Saved searches are open to everyone. | New searches cost money. Reading saved ones does not, and they are what people will share. |
| Current app | Replaced by the new design. "Looks like" search stays and moves to BigQuery. Heatmaps and Create are removed. | Pablo found the heatmap awkward to move around, above all on a phone. Without it, nothing needs the 3 GB of data in memory. |

## Rules for whoever builds this

- Work on a branch. Do not push, deploy or touch the production server without asking.
- `README.md` has an uncommitted change and `scripts/SEARCH_DATA.md` is untracked. Leave both alone and stage files by explicit path.
- Commits use an imperative subject and are authored by Pablo alone, with no AI attribution. The repo is public, so keep out keys, server addresses and personal details.
- Google Cloud project: `tierra-ai`. Use `gcloud auth application-default login` locally and the service's own identity on Cloud Run. Never create a key file.
- Ask before any step expected to cost more than $10. Put a byte limit on every BigQuery query and a dollar limit in every script that calls Gemini.
- Fix the pass marks before running a test, and do not tune after seeing results. If a mark has to change, record it.
- Read "Data sources" in `PLAN.md` before touching the AlphaEarth files. They run south to north, names do not match across years, and full-size reads are very slow.
- Pin the package versions and fix the random seeds. Keep one test that a known mine lands in the right square, which catches flipped maps, and one for converting the stored numbers.
- Dry-run every new BigQuery query before running it.
- Keep it small. Reuse the scripts in this folder. Leave one runnable check behind for each piece of logic.

## Phase 1: can Gemini find the examples?

This is the biggest open risk, and it is cheap to test. It needs no new infrastructure.

Build `change/agent.py`, which takes a question and returns:

```json
{"what": "a solar farm", "title": "New solar farms", "area": ["Chile"], "since": 2018, "ask": null,
 "examples": [{"name": "", "lat": 0, "lon": 0, "built": "2021", "source": "https://..."}],
 "lookalikes": [{"name": "", "what": "reservoir", "lat": 0, "lon": 0, "source": "https://..."}]}
```

How it finds places, as built:

1. Gemini turns the question into OpenStreetMap tags, a list of countries, and any real places it already knows.
2. OpenStreetMap returns every matching place added since mid-2018. Older entries cannot be new.
3. AlphaEarth picks the 320 m square that changed most in each place, and puts the places that changed most first.
4. `judge.py` checks up to 40 of them in the 2018 and 2025 pictures, with a stricter question: an old one that only grew or filled up is a "no".
5. Stop at 5 checked examples. It was 8 until December 30, 2026.

There is no web search. Google's terms do not allow saving results from Grounding with Google Search, showing them to other people, or building a database from them, and saved searches do all three. Brave needs a custom contract to store results. Tavily's terms do not mention storage. Exa's terms could not be read. OpenStreetMap must be credited on the page, and its share-alike rule for databases needs a check before launch.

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

**If it fails:** try a stronger Gemini model. If that fails too, start each common change from a prepared list of examples.

**Result, December 29, 2026: 2 of the 3 test questions passed.** The last three rows are extra questions, chosen before seeing any of their results. The stricter question in step 4 was added after their first run, and these are the scores with it.

| Question | Right, by eye | Time | |
|---|---|---|---|
| New solar farms in Spain | 8 of 8 | 47 s | Pass |
| New gold mines in Peru | 8 of 8 | 34 s | Pass |
| New reservoirs in Brazil | about 3 of 5 | 77 s | **Fail** |
| New reservoirs in Morocco | 8 of 8 | 40 s | Pass |
| New warehouses in Poland | 8 of 8 | 65 s | Pass |
| New solar farms in India | 8 of 8 | 52 s | Pass |

- In Brazil, the misses are old reservoirs that were low in 2018 and full in 2025. `gemini-3.1-pro-preview` did worse: it also accepted shrimp ponds and another refilled reservoir.
- Claude graded the pictures and knew which places the agent had chosen. The grading maps were not used.
- Not tested: a question with no country, things that disappear, things that are rarely on OpenStreetMap, and Flash-Lite with the look-alikes named.
- The agent does not return look-alikes. The places Gemini rejects can do that job.
- The area can be a country or, since December 29, 2026, a region such as the Amazon or Andalusia. A region is a box of longitude and latitude, so its corners can include land outside it.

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

Then try the other two changes the home page will suggest: forest cleared for farming, and growing cities. They do not block the build. If one gets fewer than 16 of 20, do not suggest it on the home page.

**If examples from another country do much worse:** keep the search, but have the agent prefer examples from the area being searched.

### Then load the world

Only after the check passes. The same script runs on about 34,000 files per year, roughly 2 to 4 hours at the same speed. Expect about 1.5 billion rows and 110 GB, which costs about $2.50 a month to store at $0.023 per GiB, and about a third less for tables left unchanged for 90 days. Cluster by country so a search in Spain reads only Spain.

Also build the small copy with the 10% that changed most, for searches with no place in them. Take the 10% within each country, not across the world. Otherwise places that change every year, such as cropland, could crowd out the rest. In testing that cut dropped about 1 in 10 mine squares and 1 in 4 solar farm squares, so the page should suggest narrowing to a country for a fuller list.

Check solar farms again in three places unlike the ones tested, such as India, the United States and Egypt, with the same pass mark.

### The "looks like" table

A second, small table serves questions such as "places like Tuscany, but warmer". It holds the 2025 numbers for the 39.6 million land squares of 2 km that the app uses today, packed the same way, with the country and temperature that place search filters on. That is about 3 GB, so roughly 10 cents a month to store and 2 cents a search.

Build it from the `grid.bin` and `search_metadata.bin` the app uses now. That grid has its own scale for each number, and the app compares the stored numbers as they are, so a table built from Google's files would rank places differently. Neither file is on Pablo's laptop. Copying them from the production server only reads from it, but still needs Pablo's OK. Check which year the grid holds, because the older notes disagree on 2024 or 2025.

**Pass:** for 20 questions, at least 9 of the top 10 places match what the current server returns, in under 3 seconds.

Grading maps: Amazon Mining Watch covers the Amazon basin only. Global Renewables Watch covers solar worldwide to mid 2024, so solar farms built after that will look like mistakes. Both maps also miss real sites. Check the "wrong" ones by eye.

### Result, December 29, 2026: reservoirs failed, so the world is not loaded

| Check | Mark | Result |
|---|---|---|
| Rows here and in BigQuery | Equal | 172,823,020 in both. Pass |
| Same answers | 48 of 50 | 49 of 50. Pass |
| Whole-continent speed | Under 3 s | 2.4, 3.2 and 2.2 s. One of three was over |
| "Looks like" | 9 of 10 the same for 20 questions, under 3 s | 19 questions gave 10 of 10. Salar de Uyuni is a tie, explained below. 2.0 to 3.0 s |
| Gold mines, South America | 16 of 20 in 4 of 5 starts | 20, 20, 20, 20, 17. Pass |
| Solar farms, South America | Same | 20, 20, 20, 20 of 20, and one start that showed only 3, all right. Pass, see the notes |
| Reservoirs, Brazil | Same | 20, 13, 15, 10 of 14, 18. **Fail**, 2 of 5 |
| Reservoirs, South America without Brazil | Same | 5, 3 of 16, 2, 19, 3. **Fail**, 1 of 5 |

A whole-continent search reads 13.8 GB, about 8 cents. Chile alone takes 2 s and half a cent.

**Why reservoirs failed.** The search finds new water. The picture check should then reject what is not a reservoir, and it does not. Outside Brazil most wrong places are fish and shrimp ponds, and the start from Argentina found mostly salt and brine ponds. The check was told that fish farms do not count and still said yes. If fish and shrimp ponds counted, the second area would score 16, 4 of 16, 19, 19 and 19. That count was made after seeing the scores, so it explains the failure and does not replace it.

How the grading worked, and its limits:

- One agent graded by eye, with as many random places mixed in. It called 1 of 100, 0 of 83 and 1 of 87 random places right. Unclear places count as wrong.
- A picture shows a mine, not what is mined. A few "gold" results look like coal or other open pits. They were not compared with the Amazon mining map.
- The first pictures were too small to recognise small sites, so the sheets now show the middle 1.3 km. The 6 solar places first marked wrong in the Brazil start are clearly solar farms at that size. Before zooming that start scored 14.
- Solar was graded before look-alikes were added. Afterwards only the 60 graded places were checked again, and 59 still passed.

What changed after seeing results:

- **The search rule.** With 20 random wrong examples, solar found almost nothing. The rule now uses 4,000 random changed squares, counts each rejected place 20 times, and divides the score by the size of the change plus 20 steps. It was chosen with the South America solar map, so solar is not an untouched test. This replaces the SQL above: there is no grouping by block, BigQuery returns the best 5,000 squares, and Python spaces them out.
- **Look-alikes.** The agent names 3 to 6 things that do not count, and the picture check gets that list. This was added after reservoirs failed the first time. It has a side effect: "new reservoirs in Spain" now finds 3 examples, under the minimum of 5. It found 6 before.

For the world load:

- Keep `size`, the length of the change, because the score needs it. Drop `block`.
- Prefer examples from the area being searched. Solar examples from Spain found only 3 places in South America.

For "looks like":

- The app caps its score at 1.0. For Salar de Uyuni 2,484 squares tie and it lists the northernmost. BigQuery ranks them.
- The grid leaves out every 2 km square that touches water, so the live app calls 7 of the 20 first test points water. The new search uses the nearest land square.

Not tested: forest cleared for farming, growing cities, and questions with no country.

Spending for the month is about $12.50: at least $6.90 on Gemini, and 2.08 TB in BigQuery, which is about $5.60 after the free 1 TiB. This is worked out from usage, not read from a bill.

### Second try, December 29, 2026: a better picture check, but reservoirs still fail

Gemini no longer answers yes or no. It describes the box, then picks what appeared from a list: the thing asked for, its look-alikes, "something else", "nothing new" or "too unclear". It sees the middle 1.3 km instead of 2.5 km. The marks were set first: at least 80% of accepted places right, and at least 80% of real reservoirs or 90% of real mines and solar farms kept.

| Places already graded | Accepted places that are right | Real ones kept |
|---|---|---|
| Reservoirs, Brazil, used to choose between two versions | 97%, was 82% | 90% |
| Reservoirs, rest of South America | 83%, was 33% | 100% |
| Solar farms, 40 places | 100% | 100% |
| Gold mines, first 40 places | 97% | 74%. **Fail** |
| Gold mines, the other 60, after the fix below | 98% | 97% |

Gold failed first because the agent listed copper mines as a look-alike, and no picture shows which metal is mined. The agent is now told to leave out things that look the same from above.

These places had all passed the old check, so this does not show how many real places the new check misses in a fresh search.

Then the whole search ran in an area nothing was tuned on: Thailand, Vietnam, Laos and Cambodia, 12,238,076 squares in `change.southeast_asia`. Same mark, 16 of 20 right in 4 of 5 starts.

| Examples from | Right |
|---|---|
| India | 20 of 20 |
| Argentina | 18 of 20 |
| Brazil | 6 of 16 |
| Spain, only 3 examples | 1 of 6 |
| Morocco | 1 of 9. 25 of its 80 checks did not run because the spending cap was reached |

**Fail**, 2 of 5. One of 66 random places was called right. The wrong places are now mostly existing lakes and rivers that got bigger, plus pits and basins that are hard to name. Counting those as right would give 20, 19, 12 of 16, 3 of 6 and 2 of 9, which still fails.

The three weak starts found few reservoirs at all: 1 to 7 of each 20 places checked passed in most rounds. So the picture check is no longer the main problem. Examples from another part of the world do not always describe what a reservoir looks like here. All five starts used faraway examples. The real product looks for examples inside the area asked about, and that has not been tested here.

This cost about $3: $2.89 for 717 picture checks, and about 11 cents in BigQuery.

### With local examples, December 29, 2026: 19 of 20

One more search in the same four countries, this time the way the product works: the agent found its own examples there. It found 8 in 64 s. The search then took 49 s and 40 picture checks, and 19 of the 20 places shown were right in the blind check. None of the 20 random places was called right. The one mistake is a mine waste pond. It cost about 16 cents in Gemini checks.

This is one search, not five, so it does not replace the failed mark above. What it settles: the agent must look for examples inside the area asked about, and use faraway ones only when it finds too few. When it has to, the page should say the results are less certain. Reservoirs stay off the home page suggestions for now.

## Phase 3: the service

A small FastAPI service in `change/`, on Cloud Run, scaling to zero.

| Call | What it does |
|---|---|
| `POST /changes` | Takes a question. Returns a saved search, a question back, or a new search id. |
| `GET /changes/{id}` | Current step, examples, results so far. The page asks every 2 seconds. |
| `POST /changes/{id}/flag` | "This isn't a mine" |

Finished searches, the list for the home page and all pictures are files in Cloud Storage that the page reads directly.

Phase 7 opens these same calls to other developers. So keep the checks for sign-in, limits and spending in the service, never in the page, and return plain data with no page layout in it.

The agent replaces the current OpenAI prompt reader with Gemini, so the app needs one AI provider. Keep what the current place search already does well, in `internal/api/natural_search.go`:

- Filters for country, continent and temperature, such as "but warmer"
- Asking which place someone means when a name fits several
- Place names for results, from GeoNames
- A limit of 500 characters per question

The agent first decides if a question means "looks like" or "changed like". A "looks like" question needs one BigQuery search and no Gemini checks, so it is answered directly in seconds. The rest of this section is about changes.

A change search takes minutes, so it runs as a Cloud Task. Tasks can run for up to 30 minutes, and progress is written to Firestore after each step. A closed browser tab does not lose the search. A task can be retried, so every step must check what is already saved before it spends money.

The learning rounds, from `gemini_loop.py`:

1. Score, take the best 20 places not yet checked, and send them to Gemini in parallel.
2. "Yes" places join the good examples, "no" places join the bad ones, and "unsure" places are left out.
3. Fit again, for 4 rounds at most.
4. It stops once 10 places have a "yes", or 20 if the visitor asked for more. If there are fewer, show fewer.

Expected time for the rounds: 1 to 2 minutes. Fetching two new pictures took about 8 seconds and a Gemini answer about 4 seconds. The slowest round in the test took 28 seconds, with several searches running at once.

Show the first round's "yes" places straight away and let the list improve while the person looks around.

Pictures come from Sentinel-2 through the Microsoft Planetary Computer, using the clearest May to September scene of each year. That season suited Peru and Spain. It is winter in the far south, so pick the clearest, greenest months by region before loading the world. Show "Contains modified Copernicus Sentinel data 2018 and 2025" with every picture. Do not use the EOX pictures from the first report, because their licence is non-commercial.

### Built so far, December 29, 2026

`change/service.py` runs on a laptop and saves searches as files. "New solar farms in Vietnam" ran through it from start to finish: examples after 58 s, first places after 86 s, done in 170 s, 20 places. At least 19 are clearly new solar farms, looked at without a blind check. That session cost 19 cents, including a "looks like" search and the start of a repeat.

- The same thing in the same area has one id, so it is paid for once. The agent sees what was searched before and uses the same words, so "photovoltaic parks" finds "a solar farm".
- With fewer than 5 local examples it borrows from saved searches for the same thing elsewhere, and says the results are less certain.
- It shows 10 places. "Show more" goes up to 20, and only then does it search further. Pablo asked for this. "New solar farms in Thailand" gave its first 10 in 85 s for 12.5 cents, and 20 after another 85 s.
- A round waits 45 s at most for its picture checks. One slow answer from Gemini once held up a search for over two minutes.
- It refuses a new search when it could pass the $5 a day. Saved searches keep working.
- `test_service.py` checks these rules for free.

Place names come from GeoNames (`change/names.py`). "Looks like" searches are saved too, so they have an address and a repeat is free.

Still to do: the "since" year filter, asking which place is meant when a name fits several, the right season for pictures in the far south, and moving to Cloud Run, Cloud Tasks, Firestore and Cloud Storage. There is no sign-in, so it must not go online yet.

## Phase 4: the new design

Build the mockup Pablo approved, linked at the top: 8 phone screens and 5 desktop screens. It replaces the current page. It has three main screens and no tabs.

```text
Ask ── a question ──────────► Results (picture grid) ── tap ──► Place
 │                                 │        ▲                     │
 │                                 │        └── "More like this" ─┘
 ├─ a saved search ───────────────►│
 └─ pick a place on the map ──────►└─► the same results on the map
```

It uses Similar Earth's own look: Plus Jakarta Sans, gold `#E3B448` on dark `#12121a` with `#1a1a25` cards. The headline is "Find anywhere on Earth that changed like this, or looks like this." Changes come first, because before and after pictures explain themselves.

| Screen | What it does |
|---|---|
| Ask | One box, a few example questions, saved searches, and "Pick a place on the map" |
| Results | What the agent understood, with a "Change" link. Buttons to show one country at a time. Then the numbered picture grid, each one split into 2018 and 2025 with a line that slides, and a switch that flips all of them at once. On desktop a map with matching numbers sits beside it. On a phone the map is one tap away. |
| Place | Opens beside the tiles on a desktop and over them on a phone, with previous and next, so nobody has to go back. One result up close with the same sliding line, and a button for each year to compare with 2018, your example beside it, "More like this", "Not a match" and "Next match" |
| Pick a place | Move the map under a fixed pin, then choose "changed like this" or "looks like this" |

What has changed since the mockup was drawn:

| In the mockup | Now |
|---|---|
| "Show me one new solar farm" when there is no example | Not needed. The agent finds its own examples. If it cannot, it offers this screen. |
| "Mining since 2019" on each result, and a chart of hectares per year | Removed. Those numbers came from the mining map. For other changes we cannot tell the year well enough: the best test was exactly right about 1 time in 3. In their place, the Place screen lets people step through one picture per year, 2018 to 2025, and see for themselves when it changed. Load these only when someone opens a place. |
| Any "from" and "to" year | "From" is the approximate filter, and "to" is always 2025 |
| Yearly pictures from EOX | Sentinel-2 pictures, because the EOX licence is non-commercial |

### Built so far

The new page is at `frontend/new.html`, with its code in `frontend/src/next/`. Today's page is untouched until the new one covers everything. To see it, run the service from phase 3 on port 8090, run `npx vite` in `frontend`, and open `http://localhost:3000/new.html`.

Working: Ask, Results, Place with a picture for each year, the map, picking a place for "looks like", live steps, the question back, and the empty and failed messages.

"Looks like" was weak, so Pablo asked for changes on December 29, 2026:

- The agent suggests 4 typical spots and Gemini picks the best one from pictures. For "Tuscany" a point from memory once landed beside factories, and every result followed it.
- "Warmer" and "colder" ask how much, unless the question has a number. The least is 1 °C.
- The example's own region is left out.
- Gemini compares each result with the example, writes one line on what they share, and leaves out the different ones. The example stays in view next to the results. "Places like Tuscany, but 1 to 3 °C warmer" took 35 s.

First searches on the whole world table, December 29, 2026. The agent that built it looked at the pictures, so these are not graded against a map:

| Search | Looks right | Time |
|---|---|---|
| New gold mines in Peru | 10 of 10 | 65 s |
| New solar farms worldwide, at most 3 per country | 9 of 10, in 8 countries | 143 s |
| New solar farms in Andalusia | Not looked at | 61 s |
| Deforestation in the Amazon | 10 of 10 | 66 s |
| Forest cleared for farming in Brazil | 10 of 10 | 126 s |
| New neighborhoods built on desert in Egypt | 9 of 10 | 50 s |
| Growing cities in India | About half | 135 s |

The first Amazon search was mostly wrong. It looked for "a cleared forest field" and found old pasture turned into crops. When something is lost, the agent now has to say what was there in 2018.

Growing cities is the weak one. The first India search found mostly warehouses and factories. The agent now looks for new neighborhoods of homes and lists those as wrong answers, but in India homes go up one by one at the edge of a town, and one example was not enough to learn from.

The start year filter works for any year since December 29, 2026. People type "since 2023" or pick the year on the results page. Each start year is its own saved search and reuses the examples and picture checks of the first one. "Since 2019" shows the normal results, because the first pictures are from the summer of 2018. By eye, all 10 solar farms in Andalusia "since 2023" were missing in the 2022 picture. It took 140 s, and gold mines in Peru since 2021 took 68 s.

The headline is a switch: "Find anywhere on Earth that [changed like this] [looks like this]". Pablo asked for it because the second way was below the fold. Each side has its own hint, example and 8 searches picked by eye. The choice is only a hint to the agent, which follows the question if it clearly means the other one. The list is `HOME` in `change/service.py`. The searches themselves are files in `change/data/searches/`, which is not in git, so they have to be copied when the app goes online.

- **Featured maps:** all 14 are "looks like" searches with several examples and keep their old address, such as `?s=avocado`. `change/featured.py` makes them, about 6 cents each. Only 4 are on the home page. The pins of the others are often beside the thing they name: most "solar farm" pins show empty desert.
- **Maps people shared:** `?map=ID` asks today's API for the pins and opens a search with them. Tested with a made-up map only, not with real ones.
- **`?query=ID` links** are not supported. Today's server forgets those when it restarts.
- **Bright places:** snow and sand came out plain white. Those pictures now use the raw bands, with the brightness set for each place.
- **New nickel mines in Indonesia** found no examples, so it gives no results.

- **Our own copy of the map:** the free OpenStreetMap server was down on December 29 and "new avocado orchards in Colombia" wrongly said that no examples exist. Examples now come from `change.mapped` first: 43 million places from Overture Maps, 4.6 GB, made with `change/load.py mapped`. It has no buildings, so warehouses still need the public servers, now three of them. If no server answers and there are no examples, the page says to try again.
- **Exact tags only:** "orchard" in Colombia gave oil palms as avocado examples, because the picture check cannot tell them apart. The agent now leaves out tags that mostly mean something else, and also looks for the local word.
- **Avocados in Colombia** now gives 3 places from 1 example, all in the coffee region. The pictures cannot confirm the crop. Searches for one crop are the weak spot. How many examples pass the check changes from run to run: 5 in one, 1 in the next.

- **Before a new search starts**, the page says what it understood and offers up to 3 smaller areas. Nothing is spent on the search until they say yes. A saved search opens at once. "Looks like" has no such step, because it takes seconds.
- **While it runs**, the page shows three steps, a bar and about how long is left. The time is a guess from about ten runs (`LEFT` in `change/service.py`).
- **When something breaks:** a search that fails runs once more by itself. After that it is saved as failed with the reason. A restart of the service picks up running searches, at most 4 starts each. Tested on December 29 by killing the service and reloading the page in the middle of a search. On Cloud Run, Cloud Tasks does the restarting, and searches saved as failed are the list to look through.
- **A slow Gemini answer** once took 63 seconds to understand a question. It is now asked a second time after 12 seconds.

Not built yet:

- Removing a wrong example, and link previews.

Screens the mockup does not have yet. Draw them and show Pablo before building:

- **Working:** live steps in plain words, such as "Found 5 solar farms to learn from" and "Checked 40 places, 26 look right". Examples and first results appear as they are found. The person can remove a wrong example.
- **Question back:** one line and 2 to 4 buttons, only when needed.
- **Sign in:** only when someone starts a second new change search. Keep what they typed, and run it as soon as they are signed in.
- **Later start year:** results that look older sit behind one link, and the list says "approximately since 2021".
- **Empty or failed:** say what happened and what to try. "We found 6 places in Uruguay. Search nearby countries too?"

"More like this" and picking your own place start from one example. Tests showed one example is weak, so Gemini first says in words what changed there, and the agent finds more examples of it. Built on December 29, 2026: it looks at the square that changed most within 600 m, says what it sees, and asks whether to search the country or the world. It named a solar farm in Chile and a skyscraper in New York, and found no change in the Sahara. It took 15 to 60 s to answer.

"Not a match" hides the result for that person and counts as a flag. It does not run the search again. "More like this" is a new search, so it counts towards the limit.

Nothing from today's app should break or vanish without a replacement:

| Today | In the new design |
|---|---|
| Featured maps, such as wheat, mangroves and avocado | Saved "looks like" searches on the home page, built from the same reference places |
| Maps people made and shared | The same link opens a "looks like" picture grid, built from the pins saved with the map |
| Making a map from several pins | Removed. Pick one place, then "More like this". |
| Heatmaps and the 10 m zoom | Removed. The pictures already show 10 m detail. |

Every search has its own address, so it can be shared, with a picture and title in the link preview.

Credit the sources on the page: AlphaEarth, Copernicus Sentinel-2, Copernicus Climate Change Service for temperature, and GeoNames. Say that temperatures are averages for 1991 to 2020.

Tell people plainly that the app makes mistakes. This matters most for gold mining, where a wrong label could accuse someone. Show these lines next to the results, not only on an about page:

- Every result list, including saved and shared ones: "Found by AI from satellite data. Some results will be wrong. Nobody has checked these places on the ground."
- Lists with a later start year, as well: "Dates are approximate, with above 70% accuracy in our tests."

The 70% is from `since_test.py`: 86 of 120 places right, or 72%. It covers dates only, not whether the change is real. Update the line if a later test gives a different number.

It must work on a phone, by keyboard and with a screen reader. The 2018 / 2025 switch must work without dragging.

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
- **Same change, new area:** skip looking for examples. Start from the saved examples and checks.
- **Matching:** give the agent the list of saved changes and let it pick one or none. That is enough for a few hundred. Use embeddings if the list outgrows it.
- **Quality:** only save examples and results with a "yes" from the picture check. After 2 flags from different visitors, hide a result until it is checked again.
- **Privacy:** the public page shows the cleaned-up title, never the raw question or who asked. Say so before the first search. The link between an account and its searches is private and only feeds that person's "My searches" list.

Before launch, run 10 to 15 change searches ourselves so the home page is not empty and common questions are instant. Include gold mining, forest cleared for farming and growing cities if they passed in phase 2. Add the featured maps as "looks like" searches.

## Phase 6: accounts, limits and launch

Estimated cost of one new search, before finding examples, which cost 2 to 13 cents in phase 1:

| Part | Now | From January 1, 2027 |
|---|---|---|
| 5 BigQuery searches: one country, or the world on the small copy | up to $0.35 | up to $0.35 |
| About 100 Gemini Flash checks | $0.29 | $0.57 |
| **Total** | **about $0.30 to $0.65** | **about $0.60 to $0.95** |
| Only for a later start year: up to 40 more checks | up to $0.15 | up to $0.30 |

Most countries cost a few cents or less for the BigQuery part. Stopping early cuts both. Saved searches cost almost nothing. The first 1 TiB of BigQuery searching each month is free, which covers roughly 18 worldwide searches or many more in single countries.

### Accounts

**Built on December 29, 2026, in `change/people.py`.** It uses Google's own sign-in button and Google's library to check the answer, not Firebase as first planned. That needs one public client ID and no extra product, and visitor accounts are ours. Free checks: `change/test_people.py`. The page was tested in Chrome with a stand-in for Google.

- The client ID is in the code, because it is public. The client secret is not used anywhere. The Google app is in "Testing", so only listed test users can sign in. Publish it at launch. `CHANGE_FREE` (1) and `CHANGE_DAILY` (3) are the limits.
- A search that finds nothing is not counted, like one that fails. "Show more" is not counted either.
- Before launch: try the real Google button. Read the privacy page against the real hosting, above all how long access logs keep addresses, and that a reload puts the typed words in the address. Tell uvicorn to trust the proxy's address header, or all visitors count as one.

| Who | New searches | Saved searches |
|---|---|---|
| Visitor without an account | 1 in total | Open to all |
| Signed-in user | Suggested: 3 a day | Open to all, plus "My searches" |

- Give a visitor a hidden anonymous account when they start their first new search, not on every page view. When they sign in, link it so that search moves into their account.
- A question that matches a saved search does not use up the free one. Neither does a "looks like" search, at about 2 cents each, or a search that fails. "Looks like" searches still count towards the daily limit.
- Clearing cookies or using a private window gives a fresh visitor. Also limit new searches without an account to 3 a day per network address, so an office or school is not blocked after one. The daily spending limit covers the rest.
- The service checks sign-in and limits itself. The page only shows them.
- Store the account id, email and name, and nothing else. Add a short privacy page and a way to delete the account before launch.

### Limits

New searches cost money, so limits come before launch:

- A daily spending limit kept by the service. $5 a day, which is about 5 to 8 new searches at January prices and at most about $150 a month. When it is reached, saved searches still work and the page says so.
- One running search at a time per person, on top of the account limits above.
- A maximum number of bytes on every query, and a maximum number of Gemini calls per search.
- BigQuery's own daily limit for the project, set to 1 TiB, or about $6. It works even if our code has a bug. Google calls it approximate, so keep the other limits too.
- A Google Cloud budget alert. It sends an email but does not stop spending, so it is only a backup.

### Going online

`change/deploy.sh` makes everything and sends the app. `change/Dockerfile` is the package: it was built and tested on a laptop, with one real "looks like" search, using 394 MB of memory.

- Cloud Tasks starts each search as a request to `/run/ID`, because Cloud Run stops work that is not part of a request. It calls again if the service goes down. Only the queue's own account may use that address.
- **First try, December 30, 2026:** one always-on copy with 1 processor and 2 GB did everything. Two real searches finished (Iran lakes 25 cents, Patagonia glaciers 26 cents), but one of them ran out of memory, and visitors got errors while a search ran. The queue restarted the search and it finished.
- **So it is split in two**, both from the same package and the same bucket. The pages part is one copy, always on, with 1 processor and 1 GB. Pablo wants nobody to wait for the app to start. The search part starts one copy for each search, at most 4, with 2 processors and 4 GB, and stops when nobody searches.
- Measured in the package on a laptop: a search needs up to 1.1 GB, the pages 0.44 GB with 24 visitors at once and no errors.
- Accounts and limits count on there being only one pages copy.
- One person or address can ask 40 questions a day (`CHANGE_ASKS`), so nobody can use up the $5 for everyone.
- The hidden address serves the page too. The new page moves to similar.earth later.
- Check on the hidden address: a full change search, its memory, and a new version going online while a search runs. None of these can be tried on a laptop.
- Cloud Run keeps request logs with network addresses for 30 days unless told otherwise. Turn that off or correct the privacy page.

Launch steps, each needing Pablo's go-ahead: deploy the service, load the starter searches, put the new design at a hidden address, test it live, then replace the current page with it.

**Done when:** a visitor can ask for a new change anywhere on land and get checked results without help, a repeat question loads in under 2 seconds, the free search, sign-in and spending limits have been seen to work, and the phase 2 accuracy marks still hold on the live service.

## Phase 7: API and MCP connector

The first step after launch. It lets developers use the search in their own apps, and lets AI assistants use it as a tool. It waits until after launch so it does not delay the site, and so the results are proven before others rely on them.

```text
                    ┌─ the website
search service ─────┼─ public API      for developers' own apps
                    └─ MCP connector   for AI assistants, such as Claude
```

Both offer the same actions and use the service from phase 3. The connector is a thin layer over the API with no search logic of its own.

| Action | What it returns | Who can use it | Cost to us |
|---|---|---|---|
| `list_searches` | Saved searches, filtered by change or country | Anyone | Almost nothing |
| `get_search` | Status, places, pictures and what changed. Also as a GeoJSON map file. | Anyone, for finished searches | Almost nothing |
| `find_similar_places` | Places that look like a place or a description | Personal key | About 2 cents |
| `start_change_search` | A search id at once, or a question back | Personal key | About $0.60 to $0.95 from January 1, 2027 |

A change search takes minutes, so `start_change_search` never waits for the result. The assistant or app calls `get_search` until it is finished. If the same search is already saved, it returns that one for free.

**Keys and limits**

- A signed-in person creates a key on their account page and can delete it there. Show it once and store only a hash of it.
- A key shares its owner's limit of 3 new searches a day. It does not add more.
- All new searches count towards the same $5 a day, whether they come from the site, the API or the connector. Let keys use at most half of it, so scripts cannot use up the day for people on the site.
- Limit requests per minute for everyone, including for saved searches.
- Anyone who needs more can run their own copy from the repo, on their own Google Cloud bill. Write the steps for that.

**Every answer carries the warnings with it:** the notice that results are found by AI and not checked on the ground, the date notice when a later start year is used, and the source credits. Assistants repeat what they are given, and nobody sees the notices on our page this way. Results hidden by flags are left out here too.

Treat questions from keys as untrusted text, with the same 500 character limit as the site.

**First step built on December 29, 2026, in `change/connector.py`.** Pablo chose the connector only, and no API for now. It reads saved searches and shows their pictures. Claude, given only this connector, answered "find new solar farms in Chile" and "show me new gold mines in Peru" with links and the warning. Starting a new search from it comes next.

**Sign-in added on December 30, 2026, in `change/apps.py`.** Pablo decided that everybody signs in to use the connector, and that we keep what they ask through it. The approval screen and the privacy page say so. Apps register themselves and sign in with OAuth, on top of the Google sign-in. Codex and Claude Code were tested for real. `change/asked.py` lists what people asked.

Check before building: how assistants currently sign in to remote MCP connectors. If a personal key is not enough for the main ones, use the Google sign-in from phase 6.

**Done when**

1. A developer who has never seen the project gets saved gold mines from the API in under 5 minutes, using only the docs.
2. Claude, through the connector, answers "find new solar farms in Chile" from start to finish, and passes on the warning.
3. A fourth new search in one day with the same key is refused with a clear message, and so is any search after the daily limit is reached.

### Also after launch

1. Update the README and the repo, so people can see how it works and run it.
2. Write a public tutorial on searching satellite data with BigQuery. Use mines as the example, and show the connector.
3. Turn off the old server, about two weeks after similar.earth points to Google. Save its data and the visit numbers first.

## Leaving the old server

Decided on December 29, 2026. The new app launches straight on Google, and the old server is not part of it.

- **The domain.** Firebase Hosting stands in front of the pages (`change/hosting.py`). It lets only a cookie named `__session` through, and stops a request after 60 seconds.
- **Old maps.** The 14 old public maps are saved searches in the new app, and their old links open them.
- **Counting visits.** Plausible stays behind. Cloudflare Web Analytics replaces it, free. It shows the last six months and counts visits, not people.

## Not in the first version

- An earlier end year, such as "2018 to 2021", and changes that were later undone.
- Comments and alerts.
- Google's population data.
- Other satellite models, such as OlmoEarth, and a detector trained on many labelled mines. Pablo dropped both.

## Order of work

| Phase | Depends on | Result |
|---|---|---|
| 1. Agent test | Nothing | Pass or fail on the biggest risk |
| 2. Load and accuracy | Phase 1 passing | South America checked, then the world and the "looks like" table loaded |
| 3. Service | Phase 2 passing | A search that works from the command line |
| 4. New design | Phase 3 | The approved mockup, working in the browser |
| 5. Knowledge base | Phase 3. Can run alongside phase 4. | Instant repeats and a home page |
| 6. Accounts, limits and launch | All of the above | Live on similar.earth |
| 7. API and MCP connector | Phase 6 | Developers and AI assistants can use the search |

## Sources

- AlphaEarth Foundations Satellite Embedding, Google and Google DeepMind, CC BY 4.0
- Amazon Mining Watch, CC BY 4.0
- [Global Renewables Watch](https://github.com/microsoft/global-renewables-watch), MIT
- Copernicus Sentinel-2, through the Microsoft Planetary Computer
- [Gemini pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing), [BigQuery pricing](https://cloud.google.com/bigquery/pricing), [BigQuery daily limits](https://docs.cloud.google.com/bigquery/docs/custom-quotas), [Firebase pricing](https://firebase.google.com/pricing), [Cloud Tasks limits](https://docs.cloud.google.com/tasks/docs/creating-http-target-tasks), [BigQuery operators](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/operators), read in December 2026
