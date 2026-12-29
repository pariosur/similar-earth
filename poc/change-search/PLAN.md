# Change search proof of concept: plan

This plan is written for a coding agent that has no other context. Everything needed is here. Where a fact is marked "checked", it was verified by hand in December 2026. Where it is marked "unchecked", verify it before relying on it.

## What this is for

Similar Earth (this repo) lets a user pick a place and find places that look like it. It scans a 2 km grid of AlphaEarth satellite embeddings: 64 numbers per cell, one grid for 2024.

The owner wants to add change search: pick a place that changed, and find other places that changed the same way. The first use case is new gold mining in the Amazon. A redesign is also planned in which a search returns a short list of places with before and after pictures, not a heatmap of the whole planet.

Before building any of that, three questions need answers:

1. Does change search find the right places, and at what cell size does it stop working?
2. Is BigQuery fast and cheap enough to run the search?
3. Can a change search start with no example at all, by ranking cells on how much they changed?

This proof of concept answers those three questions and nothing else. It produces a short report with numbers and pictures. It does not change the app.

## Rules

- Work on a branch named `poc/change-search`, created from the current HEAD with `git switch -c poc/change-search`. Put every file under `poc/change-search/`.
- The working tree has an uncommitted change to `README.md` and an untracked `scripts/SEARCH_DATA.md`. They are not yours. Leave them alone and never stage them. Stage files by explicit path only.
- Do not change the existing app, its scripts or its config.
- Do not push, deploy, or connect to the production server.
- Commit locally as you go. Use imperative subjects. Add no AI attribution trailer or footer. The repo is public.
- Do not commit data files, pictures or credentials. Add a `.gitignore` in the folder for `data/`, `pictures/` and `.venv/`.
- Ask the owner before any step that could cost more than $10 in total. Test 2 is the only step that costs money, and it has its own cap below.
- Do not create cloud accounts or projects, and do not turn on billing. The owner supplies the Google Cloud project for test 2. If none has been supplied, skip test 2 and say so in the report.
- Every number in the "Frozen setup" section is fixed before any search runs. If one has to change, stop and ask the owner first, then record the change in the report. Do not tune the setup after seeing results.
- `uv` is not installed on the owner's machine. Use `python3 -m venv poc/change-search/.venv`.
- Keep scripts fast. Run downloads in 8 to 16 parallel threads. Cache every download under `data/` so a rerun does not fetch again.
- Keep the code small: about three scripts, no framework, no notebooks. Leave one runnable self-check behind (see "Self-checks").

## Data sources

### AlphaEarth annual embeddings (checked)

- Bucket: `gs://alphaearth_foundations/satellite_embedding/v1/annual/<year>/<utm_zone>/`. Years 2017 to 2025 are present. Anonymous HTTP access works, for example `https://storage.googleapis.com/alphaearth_foundations/satellite_embedding/v1/annual/2025/19S/x0gpl8gi45lo8hqcm-0000000000-0000000000.tiff`.
- List a folder with `https://storage.googleapis.com/storage/v1/b/alphaearth_foundations/o?prefix=satellite_embedding/v1/annual/2018/19S/`.
- An index file exists at `satellite_embedding/v1/annual/aef_index.parquet`. Its columns are unchecked. Inspect it before use.
- File names are opaque. Do not assume a name means the same footprint in another year. Match files across years by their bounds.
- Each file: 8192 x 8192 pixels at 10 m, 64 bands, int8, nodata -128, zstd, 1024-pixel blocks, about 3.5 GB. CRS is the UTM zone, for example EPSG:32719.
- The transform has a positive y step, for example `(10, 0, 500000, 0, 10, 3774080)`. Rows run south to north. Code that assumes north-up will silently flip the data. Always go through the dataset transform.
- The files are band-interleaved. A full-resolution read of even a 48 x 48 window pulls about 40 MB and took 25 to 31 seconds from a laptop. Do not read at full resolution in a loop.
- Overviews exist at factors 2, 4, 8, and so on up to 8192. Per Google's documentation, each overview pixel is the mean of the pixels under it, with the length normalized. Read the overview level you need directly. Do not average the 10 m data yourself.
- Convert stored values with `((v / 127.5) ** 2) * sign(v)`. If any band of a pixel is -128, the pixel is masked.

Overview levels used here:

| Cell size | Overview factor | rasterio `overview_level` |
|---|---|---|
| 80 m | 8 | 2 |
| 320 m | 32 | 4 |
| 640 m | 64 | 5 |
| 1,280 m | 128 | 6 |
| 2,560 m | 256 | 7 |

Open files through `/vsicurl/` with `GDAL_DISABLE_READDIR_ON_OPEN=EMPTY_DIR`. Save each tile and level as a `.npy` file under `data/`. A rough guess is 55 MB of download per tile at 80 m and far less at the coarser levels, so a few GB in total. That guess is unchecked.

### Amazon Mining Watch mining map (checked)

- URL: `https://data.source.coop/earthgenome/amazon-mining-watch/amazon_basin_mining_scar_masks.tif`, 64,909,016 bytes. A plain `curl` timed out part way. Use `curl -C -` or parallel range requests.
- EPSG:4326, one uint16 band, 393,333 x 300,780 pixels, pixel size 0.00009 degrees (about 10 m), nodata 0.
- Pixel values say when mining was first detected: `2018` to `2024` for a year, `20251` to `20254` for the quarters of 2025, `20261` to `20263` for quarters of 2026. There is no plain `2025`.
- The `2018` class is about five times larger than any later year. Treat it as "already mined by 2018". Confirm this against the dataset's documentation (unchecked).
- Licence CC BY 4.0. The publisher says the masks are still in development and tend to draw mines larger than they are. The truth is imperfect, which is why the report includes pictures.

### Hansen Global Forest Change, loss year (checked for three tiles)

- `https://storage.googleapis.com/earthenginepartners-hansen/GFC-2025-v1.13/Hansen_GFC-2025-v1.13_lossyear_<tile>.tif`
- Tiles `10S_080W`, `10S_070W` and `00N_080W` return 200. `00N_070W` covers a small corner of the region and is unchecked.
- Pixel value is the loss year minus 2000. Used only in test 3.

### Pictures for the report

- Sentinel-2 cloudless by EOX: `https://tiles.maps.eox.at/wmts/1.0.0/<layer>/default/g/<z>/<y>/<x>.jpg`. Note the order z, y, x. Layers `s2cloudless-2018_3857`, `s2cloudless-2024_3857` and `s2cloudless-2025_3857` exist. Zoom 13 works well.
- The 2018 and later layers are CC BY-NC-SA 4.0. Use them for this report only and keep them out of git. Credit "Sentinel-2 cloudless by EOX IT Services GmbH (contains modified Copernicus Sentinel data)".

## Frozen setup

### Region and years

- Region: longitude -72.0 to -68.6, latitude -13.4 to -9.85. This is Madre de Dios, Peru, and it sits inside UTM zone 19S, so only `19S` files are needed.
- Before year 2018, after year 2024.
- An earlier count on a slightly wider rectangle found about 5,000 patches of new mining and about 6,700 of old mining. Thirty-two of roughly 270 blocks of 25 km held new mining, and the counts per block were very uneven: the top block had 990, the median block about 40. Expect the same shape here.

### Labels

Build one grid per cell size, aligned to the embedding overview pixels. For each cell, compute three fractions by resampling binary masks of the mining map onto the cell grid with average resampling:

- `new_frac`: share of the cell first detected in 2019 to 2024.
- `old_frac`: share of the cell with value 2018.
- `late_frac`: share of the cell first detected in 2025 or 2026.

Then label each cell:

| Label | Rule |
|---|---|
| positive | `new_frac >= 0.05` |
| ignore | `0.005 <= new_frac < 0.05`, or `late_frac >= 0.005`, or the embedding is masked in either year |
| negative | everything else, including cells that only hold old mining |

Ignored cells are removed before ranking. They count as neither right nor wrong.

### Split

- Cut the region into 25 km blocks on UTM coordinates: `(floor(easting / 25000), floor(northing / 25000))`.
- Using the 640 m labels, sort the blocks that hold positives by positive count, largest first, and deal them out in turn: A, B, A, B.
- Blocks with no positives go to A when `(i + j)` is even and to B when it is odd.
- Examples come from half A. Results are scored in half B only. The same block assignment is used at every cell size.

### Examples

- An example is a positive cell in half A with `new_frac >= 0.2`. If fewer than 20 such cells exist at a cell size, use the 20 positives with the highest `new_frac`.
- Run 20 draws with seeds 0 to 19, once with 1 example and once with 5.
- With 5 examples, average the five query vectors.

### Search methods

Let `e18` and `e24` be a cell's converted embeddings scaled to unit length, and `d = e24 - e18`. Let `q18`, `q24` and `dq` be the same for the example.

| Name | Score | Role |
|---|---|---|
| looks-like | `e24 . q24` | Baseline. It should find old and new mines alike, so change search has to beat it. |
| change direction | cosine of `d` and `dq` | Candidate |
| change direction and size | `d . dq` | Candidate |
| before and after | `e18 . q18 + e24 . q24` | Candidate |
| size only | length of `d` | Test 3 only |

### Scoring

One result is one place, so results near each other are merged:

```
candidates = cells in half B, not ignored, more than 5 km from every example
sort candidates by score, highest first
picked = []
for cell in candidates:
    if cell is more than 5 km from every cell in picked:
        picked.append(cell)
    if len(picked) == 50: stop
hits = number of picked cells labelled positive
```

Before running any search, compute two reference numbers per cell size and write them into the report:

- Ceiling: run the same loop with `new_frac` as the score. This is the most hits a perfect search could get.
- Chance: the average hits over 100 random orderings.

If the ceiling is below 50 at any cell size, change the 5 km distance to 3 km for every cell size and recompute. If it is still below 50, stop and ask the owner.

### Pass bar

Judged per cell size, on the best of the three candidate methods:

| Verdict | Rule |
|---|---|
| pass | median hits over the 20 draws is 35 or more with 1 example |
| pass with help | below 35 with 1 example, 35 or more with 5 |
| fail | below 35 with 5 examples |

The product lets a user pick one place, so the 1-example result is the one that matters most. Report the median and the worst draw for both.

## Test 1: does change search find new mines?

Main run: every method, at the five cell sizes, with 1 and 5 examples, 20 draws each, on all 64 numbers.

Side runs, at 640 m and 2,560 m only:

- Isolated mines: set positives within 2 km of any 2018 mining pixel to ignore, then score again. This shows whether the search finds new sites or only the edges of old ones. No pass bar.
- End year 2025: use the 2025 embeddings as "after", and count first detections from 2019 through the end of 2025 as new. No pass bar.
- Raw values: run the best candidate method on the stored int8 values with no conversion. The app's current engine works on raw int8, so this shows whether the conversion matters.

Fewer numbers, at 320 m, 640 m, 1,280 m and 2,560 m, for the looks-like baseline and the best candidate method:

- Reduce 64 numbers to 48, 32 and 16 with PCA, written with numpy's SVD.
- Fit on 200,000 cells sampled from half A only.
- Try two fits: one on the embeddings of both years pooled, one on the change vectors `d`. A change is a small difference between two years and may sit in directions that an embedding fit throws away. The projection is linear, so a basis fitted on changes can still be applied to each year's embedding.
- Do not rescale to unit length after projecting.

At 80 m the region is about 22 million cells per year. Keep the data as int8 on disk, memory-map it, and score tile by tile.

## Test 2: is BigQuery fast and cheap enough?

Needs a Google Cloud project id and working application default credentials from the owner. If either is missing, skip this test.

Speed and cost depend on the size of the table, not on the values in it, so the table is filled with made-up numbers. Nothing is uploaded.

- Create a dataset named `change_poc` with a default table expiry of 7 days.
- Each table has 39,638,111 rows, the number of land cells in the app's 2 km grid, with an id, a latitude, a longitude and two years of 64 numbers.
- Generate rows in SQL. One array of 39 million elements may hit a size limit, so cross join two smaller arrays.

Build the same data in three layouts, because the layout decides the bill:

| Layout | Columns per year | Expected scan per year |
|---|---|---|
| A | one `ARRAY<FLOAT64>` of 64 | about 20 GB |
| B | 64 separate `FLOAT64` columns | about 20 GB |
| C | one `BYTES` value of 64 bytes, decoded in the query with `TO_CODE_POINTS` | about 2.6 GB |

At $6.25 per TiB, layout A costs about $0.12 for one year, so a two-year change search costs about $0.23, which is over the bar. Layout C is the bet for getting under it. The scan sizes above are estimates. A dry run gives the real figure.

For each layout, run two queries:

- Looks-like: the top 200 rows by dot product of one year with a query vector.
- Change: the top 200 rows by dot product of the difference between the two years with a query vector.

How to run them:

- Dry-run every query first and record the bytes.
- Set `maximum_bytes_billed` to 60 GB on every query and turn the query cache off.
- Run each query 5 times. Record wall time, bytes billed and slot milliseconds.
- Keep a running total of bytes billed across the whole test. Stop at 1.4 TiB, which is under $9.
- Optional: read the current BigQuery documentation on `VECTOR_SEARCH` and vector indexes. If an indexed looks-like search on layout A is simple to set up, time that as well.
- Drop the tables when done.

Pass: in at least one layout, the change query has a median wall time under 10 seconds and costs under $0.15.

Also report, per layout: storage in GB for one year and for nine years, and the cost per search scaled to 1,280 m and 640 m cells. Rows grow four times each time the cell size halves.

## Test 3: biggest changes with no example

- At 320 m, 640 m, 1,280 m and 2,560 m, rank every cell in the whole region that is not ignored by the length of `d`.
- Pick the top 50 with the same 5 km merging.
- Sort each of the 50 into one group: new mine (labelled positive), forest loss (Hansen loss year 2019 to 2024 covers at least 5% of the cell), or other.
- There is no pass bar. The question is whether the list is useful or mostly rivers, cloud and noise. The pictures answer that.

## Self-checks

Put these in one function that runs with `python search.py --check`:

- The cell that holds latitude -12.7407, longitude -69.9561 has `new_frac > 0` at 640 m. This is a known mine that first appears in 2019. If the check fails, the grid is flipped or misaligned.
- With the looks-like method, a query cell ranks itself first.
- For one tile, the 640 m overview is close to a normalized average of the 80 m overview, with cosine above 0.95 on most cells. This confirms the levels line up.

## What to hand back

A file at `poc/change-search/REPORT.md` with:

1. The setup as run, the counts of positive, ignore and negative cells per cell size, and the ceiling and chance numbers. Write this part before running any search and commit it.
2. Test 1 main table: cell size by method, with median and worst hits for 1 and 5 examples, and the verdict per cell size.
3. Test 1 side runs and the table for fewer numbers.
4. Test 2 table: layout by query, with seconds, bytes, cost, and the verdict.
5. Test 3 table: cell size by group.
6. Every change from this plan, and why.
7. A plain-language answer to each of the three questions at the top.

Also make picture sheets under `pictures/`, which is not committed: for the best method at 640 m and 2,560 m, and for test 3, the top 50 results with the 2018 and 2024 pictures side by side, each marked hit or miss. Give the paths in the report. Look at the misses yourself and say whether they look like real mining that the map lacks.

## What the results decide

| Result | Meaning for the product |
|---|---|
| Test 1 passes at 1,280 m or 2,560 m | A worldwide grid at that size is affordable. Build change search on it. |
| Passes only at 640 m or 320 m | It needs a finer grid, or a coarse search followed by a fine check on the top hits. Cost grows four times per halving. |
| Passes only at 80 m | A worldwide search cannot carry it. Change search would have to be limited to chosen regions. |
| Fails at every size | Stop. Search by example does not work for this kind of change. |
| Fewer numbers score within 3 hits of 64 | Safe to shrink the stored embeddings. |
| Test 2 fails in every layout | BigQuery is out. The search stays on the app's own server. |
| Test 3 list is mostly real change | A search can start from words alone, with no example. |

## Out of scope

- Any user interface, the agent that reads the user's words, and the picture service.
- A trained detector. The product searches from a few examples, so that is what is tested.
- A second region. Worth doing only after test 1 passes.
- Loading real embeddings into BigQuery.
- The OlmoEarth comparison from an earlier draft of this plan.
