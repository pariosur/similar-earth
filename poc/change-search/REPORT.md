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
