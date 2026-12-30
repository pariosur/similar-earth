# Change search proof of concept: report

The plan is in `PLAN.md`. Section 1 was written and committed before any search ran.

## 1. Setup as run

Region, years, labels, split, examples, methods, scoring and pass bar are as frozen in the plan. The merge distance stays at 5 km because the ceiling is 50 at every cell size.

| Cell size | Positive | Ignore | Negative | Positive in A | Positive in B | Example pool | Ceiling | Chance |
|---|---|---|---|---|---|---|---|---|
| 80 m | 152,425 | 67,163 | 22,526,713 | 88,581 | 63,844 | 80,052 | 50 | 0.29 |
| 320 m | 13,197 | 9,457 | 1,398,825 | 7,364 | 5,833 | 5,498 | 50 | 0.38 |
| 640 m | 3,787 | 3,847 | 347,840 | 2,020 | 1,767 | 1,311 | 50 | 0.52 |
| 1,280 m | 946 | 1,605 | 86,221 | 442 | 504 | 236 | 50 | 0.60 |
| 2,560 m | 172 | 682 | 21,375 | 61 | 111 | 26 | 50 | 0.53 |

Ceiling is the most hits out of 50 a perfect search could get. Chance is the average over 100 random orderings.

No cell in the region is masked in 2018 or 2024. Thirty-three blocks of 25 km hold positives at 640 m: 17 went to half A and 16 to half B.

Checks that passed before any search:

- The known mine at -12.7407, -69.9561 has `new_frac` 0.96 at 640 m.
- With looks-like, each of 20 random query cells ranked itself first.
- The 80 m overview averaged up to 640 m matches the 640 m overview, with cosine above 0.95 on every cell of the tile.
- All 33 embedding files covering the region have the same footprint in every year from 2017 to 2025.
- The mining map's documentation says its record starts in 2018 and is cumulative, so `2018` does mean "already mined by 2018". The copy used is dated 16 October 2026.

### Choices the plan left open, fixed before searching

- Blocks with equal positive counts are ordered by block number.
- The 1-example draw uses the first of that seed's 5 examples, so the two runs are paired.
- With 5 examples, the 2018 and 2024 vectors are averaged separately, and the change is the difference of the averages.
- "Best candidate method" at a cell size means the highest median with 1 example, then the highest median with 5, then the best worst draw.
- Isolated mines: distance runs from the nearest part of the cell, not its centre, to the nearest 80 m cell holding any 2018 mining.
- Raw values: the stored int8 numbers are used with no conversion and no scaling to unit length, which is what the app's engine does.
- PCA is fitted on centred data and applied without subtracting the mean, so all 64 components give back the main run exactly. At 1,280 m and 2,560 m half A holds fewer than 200,000 cells, so all of them are used.

## 2. Test 1: does change search find new mines?

Each entry is median / worst hits out of 50 over 20 draws. The bar is a median of 35.

| Cell size | Method | 1 example | 5 examples |
|---|---|---|---|
| 80 m | looks-like (baseline) | 12.5 / 1 | 14.5 / 4 |
| 80 m | change direction | 18.5 / 1 | 32 / 1 |
| 80 m | direction and size | 22.5 / 4 | 37.5 / 3 |
| 80 m | before and after | 15.5 / 1 | 22.5 / 7 |
| 320 m | looks-like (baseline) | 22.5 / 1 | 24 / 14 |
| 320 m | change direction | 24.5 / 2 | 27.5 / 4 |
| 320 m | direction and size | 23.5 / 5 | 22.5 / 10 |
| 320 m | before and after | 25 / 2 | 21.5 / 6 |
| 640 m | looks-like (baseline) | 22 / 5 | 24.5 / 11 |
| 640 m | change direction | 24 / 1 | 22 / 10 |
| 640 m | direction and size | 15 / 8 | 15 / 10 |
| 640 m | before and after | 21 / 5 | 19.5 / 11 |
| 1,280 m | looks-like (baseline) | 21 / 0 | 23 / 8 |
| 1,280 m | change direction | 9.5 / 1 | 19 / 8 |
| 1,280 m | direction and size | 13.5 / 9 | 12.5 / 9 |
| 1,280 m | before and after | 17.5 / 0 | 17 / 5 |
| 2,560 m | looks-like (baseline) | 15 / 3 | 18 / 5 |
| 2,560 m | change direction | 8 / 2 | 11 / 5 |
| 2,560 m | direction and size | 4 / 3 | 4 / 3 |
| 2,560 m | before and after | 12 / 2 | 11 / 2 |

Verdicts, on the best of the three change methods:

| Cell size | Best median, 1 example | Best median, 5 examples | Looks-like, 1 / 5 examples | Verdict |
|---|---|---|---|---|
| 80 m | 22.5 (direction and size) | 37.5 (direction and size) | 12.5 / 14.5 | pass with help |
| 320 m | 25 (before and after) | 27.5 (change direction) | 22.5 / 24 | fail |
| 640 m | 24 (change direction) | 22 (change direction) | 22 / 24.5 | fail |
| 1,280 m | 17.5 (before and after) | 19 (change direction) | 21 / 23 | fail |
| 2,560 m | 12 (before and after) | 11 (change direction) | 15 / 18 | fail |

No cell size passes with one example. Only 80 m passes, and it needs five examples. At 1,280 m and 2,560 m the plain looks-like baseline beats every change method.

### The top of the list is better than the top 50

I added this table after seeing the results. It does not change the verdicts. Each entry is the median number of correct results in the first 10, with 1 / 5 examples. The method shown has the best first 10 with 1 example. At 1,280 m, change direction does better with 5 examples: 9.

| Cell size | Best change method | Correct in first 10 | Looks-like |
|---|---|---|---|
| 80 m | direction and size | 8.5 / 10 | 3 / 3 |
| 320 m | direction and size | 9 / 9.5 | 5.5 / 7 |
| 640 m | change direction | 8.5 / 9 | 6 / 9 |
| 1,280 m | before and after | 7 / 7.5 | 8.5 / 8 |
| 2,560 m | before and after | 5.5 / 4 | 8 / 8 |

So at 80 m to 640 m the search does recognise new mining, and then runs into lookalikes further down the list. Two cautions apply. Half B covers about 72,000 km2, so a worldwide search would meet far more lookalikes, and this table does not predict how it would do. The bar also gets harder at coarse sizes: at 2,560 m half B holds only 52 separate places with new mining, so 35 hits means finding two thirds of them. At 320 m it holds 107.

The choice of example matters a lot. With one example, single draws range from 2 to 43 hits at 320 m for the same method.

### What the misses are

I looked at the picture sheets for one typical draw per cell size.

- 80 m, 5 examples, 37 hits: 9 of the 13 misses are rivers that moved, 2 are farm clearings, 1 is older mining, and 1 is a small bare patch I can't identify.
- 640 m, 1 example, 23 hits: most of the 27 misses are farm clearings and a few are river bends. One, at -12.9671, -70.4191, looks like mining the map lacks. Two more are possible: -12.8156, -70.6010, next to visible mining, and -12.7244, -70.3529, a small bare patch.
- 2,560 m, 1 example, 10 hits: the results are farmland and river bends that look alike in both years. In 9 of the 10 hits, more of the cell was mined by 2018 than after it. This is finding a type of landscape, not a change.

Map errors do not explain the failures. Counting all three doubtful places as hits at 640 m would give 26, not 35.

## 3. Test 1 side runs

### Isolated mines, end year 2025 and raw values

None of these has a pass bar.

| Cell size | Run | Ceiling | Method | 1 example | 5 examples |
|---|---|---|---|---|---|
| 640 m | isolated | 36 | looks-like | 2 / 0 | 2 / 0 |
| 640 m | isolated | 36 | change direction | 3.5 / 0 | 4 / 1 |
| 640 m | isolated | 36 | direction and size | 2 / 0 | 2 / 2 |
| 640 m | isolated | 36 | before and after | 2 / 0 | 2 / 0 |
| 640 m | end 2025 | 50 | looks-like | 24 / 12 | 33 / 22 |
| 640 m | end 2025 | 50 | change direction | 28 / 1 | 35.5 / 16 |
| 640 m | end 2025 | 50 | direction and size | 15 / 5 | 16.5 / 11 |
| 640 m | end 2025 | 50 | before and after | 21 / 7 | 29.5 / 12 |
| 640 m | raw | 50 | looks-like | 17 / 4 | 20 / 9 |
| 640 m | raw | 50 | change direction | 12.5 / 1 | 13 / 4 |
| 2,560 m | isolated | 4 | not run | - | - |
| 2,560 m | end 2025 | 50 | looks-like | 25 / 5 | 23.5 / 11 |
| 2,560 m | end 2025 | 50 | change direction | 11 / 0 | 11.5 / 8 |
| 2,560 m | end 2025 | 50 | direction and size | 8 / 7 | 8.5 / 6 |
| 2,560 m | end 2025 | 50 | before and after | 16 / 5 | 14.5 / 8 |
| 2,560 m | raw | 50 | looks-like | 17.5 / 1 | 17 / 6 |
| 2,560 m | raw | 50 | before and after | 8 / 2 | 10 / 2 |

- Isolated mines are mostly missed. At 640 m the best method finds 3.5 or 4 of a possible 36 with 1 or 5 examples. In the main run at 640 m, 94% of change direction hits with one example are within 2 km of mining that existed in 2018. At 2,560 m half A has only 4 isolated mines, too few to draw five examples, so that run was skipped.
- Ending in 2025 helps at 640 m: change direction goes from 24 to 28 with one example, and from 22 to 35.5 with five. More places count as new mining in that run, so the two are not a like-for-like comparison.
- Raw int8 values hurt change search. At 640 m, change direction drops from 24 to 12.5 with one example. Looks-like drops from 22 to 17 at 640 m and does not drop at 2,560 m. A change search has to convert the values first.

### Fewer numbers per cell

Median hits for the best change method at each size, with 1 / 5 examples:

| Cell size | Method | Fit on | 64 | 48 | 32 | 16 |
|---|---|---|---|---|---|---|
| 320 m | before and after | embeddings | 25 / 21.5 | 25 / 19.5 | 25 / 18 | 19.5 / 15.5 |
| 320 m | before and after | changes | 25 / 21.5 | 24.5 / 21 | 22 / 18.5 | 20.5 / 16.5 |
| 320 m | looks-like | embeddings | 22.5 / 24 | 22 / 22.5 | 22 / 21 | 18 / 17.5 |
| 320 m | looks-like | changes | 22.5 / 24 | 22.5 / 24 | 23.5 / 23 | 16 / 16 |
| 640 m | change direction | embeddings | 24 / 22 | 24 / 21.5 | 23 / 23 | 26 / 21.5 |
| 640 m | change direction | changes | 24 / 22 | 24 / 22 | 24 / 21.5 | 22.5 / 21.5 |
| 640 m | looks-like | embeddings | 22 / 24.5 | 21 / 24 | 22 / 25 | 21.5 / 23.5 |
| 640 m | looks-like | changes | 22 / 24.5 | 21 / 23.5 | 22.5 / 26 | 17.5 / 17 |
| 1,280 m | before and after | embeddings | 17.5 / 17 | 17 / 17 | 18 / 17 | 17 / 15 |
| 1,280 m | before and after | changes | 17.5 / 17 | 17 / 17 | 18.5 / 18 | 8 / 8 |
| 1,280 m | looks-like | embeddings | 21 / 23 | 20.5 / 22.5 | 20.5 / 25.5 | 23 / 27.5 |
| 1,280 m | looks-like | changes | 21 / 23 | 21.5 / 22.5 | 20.5 / 25.5 | 11.5 / 14.5 |
| 2,560 m | before and after | embeddings | 12 / 11 | 12 / 11 | 12.5 / 11.5 | 12.5 / 10 |
| 2,560 m | before and after | changes | 12 / 11 | 12 / 11 | 12.5 / 10.5 | 7 / 5 |
| 2,560 m | looks-like | embeddings | 15 / 18 | 15.5 / 17.5 | 14 / 17 | 17.5 / 18.5 |
| 2,560 m | looks-like | changes | 15 / 18 | 15.5 / 18 | 15 / 18 | 10.5 / 11 |

The PCA was fitted for 320 m and coarser, not for 80 m.

- 48 numbers are safe. The largest drop in any median is 2 hits, or 1 when the fit is on changes.
- 32 numbers fitted on changes stay within 3 hits everywhere. Fitted on embeddings, the largest drop is 3.5.
- 16 numbers are not safe. Drops reach 6.5 and 9.5.

These sizes fail the bar with all 64 numbers, so this shows that shrinking does little extra harm, not that the shrunk search is good enough.

## 4. Test 2: BigQuery

Skipped. No Google Cloud project was supplied.

## 5. Test 3: biggest changes with no example

The 50 places in the whole region that changed most, sorted into groups:

| Cell size | New mine | Forest loss | Other |
|---|---|---|---|
| 320 m | 26 | 23 | 1 |
| 640 m | 21 | 29 | 0 |
| 1,280 m | 19 | 31 | 0 |
| 2,560 m | 9 | 40 | 1 |

A place counts as forest loss when Hansen shows loss over at least 5% of the cell in 2019 to 2024.

The list is useful, and it is not noise. At 320 m the first 10 are all new mines, and 14 of the first 20. The pictures show that the rest are large new farm clearings, plus a river that changed course at number 42. At 2,560 m only one of the 50 pictures (number 49) shows no visible change, but most are farm clearings and only 9 are new mines.

The list cannot tell mining from farming by itself. It answers "what changed most here?", not "where is new mining?".

## 6. Changes from the plan

- Test 2 was not run.
- The isolated-mines run at 2,560 m was skipped because half A has only 4 such cells.
- I added the first-10 table, the count of separate places in half B, and the 2 km share after seeing results. None of them affects a verdict.
- I added picture sheets for 80 m with 5 examples and for test 3 at 320 m, because those are the best results.
- Embeddings are held in memory as int8 and scored in batches, not memory-mapped. The scores are the same.
- Nothing in the frozen setup changed.

## 7. Answers

**Does change search find the right places, and at what cell size does it stop working?** Not well enough by the bar we set. No cell size reaches 35 of 50 from one example. At 80 m it reaches 37.5 with five examples. From 320 m up it fails either way, and from 1,280 m up the existing looks-like search does better. The short list is much stronger: at 320 m about 9 of the first 10 are right. It mostly finds old mining areas that grew. It rarely finds isolated new sites.

**Is BigQuery fast and cheap enough?** Not tested.

**Can a change search start with no example?** Yes, as "show me the biggest changes in this area", at 320 m. It does not separate mining from farm clearing.

By the plan's own table, passing only at 80 m means a worldwide change search is out, and change search would be limited to chosen regions. Everything here comes from one region and one kind of change.

## Pictures

The sheets are in `poc/change-search/pictures/` and are not committed. Each result shows 2018 on the left and 2024 on the right, with the cell outlined. Test 1 sheets use the draw whose hits are closest to the median.

- `test1_80m_5ex_*.png`, `test1_640m_1ex_*.png`, `test1_2560m_1ex_*.png`
- `test3_320m_*.png`, `test3_640m_*.png`, `test3_2560m_*.png`

Imagery: Sentinel-2 cloudless by EOX IT Services GmbH (contains modified Copernicus Sentinel data), CC BY-NC-SA 4.0. Mining map: Amazon Mining Watch, CC BY 4.0. Forest loss: Hansen Global Forest Change v1.13.

To run it again: `python prep.py`, then `search.py test1 CELL`, and after that `search.py side|pca|test3 CELL` and `pictures.py`.
