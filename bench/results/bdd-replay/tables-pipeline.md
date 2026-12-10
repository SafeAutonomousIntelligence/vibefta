### whole pipeline, 79 trees solved by every engine (median of rounds, summed)

| engine | solved | analysis sum | BDD build sum (timingMs.bdd) | race | freeze | geo-mean analysis ratio to own | geo-mean BDD ratio to own |
|---|---|---|---|---|---|---|---|
| own | 80 | 67.35 s | 46.59 s | – | 1.95 s | 1.00 | 1.00 |
| own-iface | 80 | 78.05 s | 57.51 s | 19.47 s | 14.07 s | 1.08 | 1.09 |
| cudd | 80 | 99.97 s | 79.21 s | 10.09 s | 12.67 s | 1.87 | 2.32 |
| cudd-direct | 80 | 82.73 s | 61.22 s | 27.67 s | 12.65 s | 1.52 | 1.92 |
| sylvan | 79 | 173.17 s | 128.49 s | 37.29 s | 15.97 s | 3.46 | 4.35 |
| oxidd | 80 | 118.68 s | 64.80 s | 12.13 s | 13.26 s | 2.62 | 2.26 |
| buddy | 80 | 131.52 s | 107.78 s | 24.85 s | 13.30 s | 3.32 | 4.21 |

### split of the --bdd-engine time (timing build), 79 trees solved by every engine (sums)

| engine | analysis | BDD build | library calls (final builds) | manager create/reset (all attempts, part of the calls) | race | freeze | adapter + build_module | preprocessing retries | other (preprocess, instance, evaluate) |
|---|---|---|---|---|---|---|---|---|---|
| own-iface | 80.95 s | 57.07 s | 24.16 s | 3.11 s | 18.85 s | 13.88 s | 180.7 ms | 2.48 s | 21.39 s |
| cudd | 98.96 s | 78.98 s | 55.25 s | 33.71 s | 10.32 s | 13.00 s | 423.1 ms | 2.56 s | 17.42 s |
| sylvan | 178.99 s | 131.33 s | 76.82 s | 41.77 s | 37.77 s | 15.63 s | 1.11 s | 8.00 s | 39.66 s |
| oxidd | 121.09 s | 67.59 s | 40.26 s | 28.30 s | 13.34 s | 13.60 s | 384.1 ms | 5.76 s | 47.74 s |
| buddy | 130.01 s | 108.11 s | 69.29 s | 47.18 s | 24.59 s | 13.80 s | 422.9 ms | 3.17 s | 18.73 s |

(manager create/reset is included in the library calls; the clock itself adds about two clock reads per call, which is counted in the library calls.)
