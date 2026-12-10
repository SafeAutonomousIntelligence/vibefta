# Rerun analysis

Generated 2026-12-10T23:27:19+01:00 by `bench/analysis/analyze.py` from `bench/results/rerun-2026-12` and `bench/results/rerun-2026-12/check`. Rules: `rules.py` (final run's rules: 60 s / 6 GiB, solved in 2 of 3 repetitions, median time, own clocks, cross-check of >= 2 other families at 1e-4).

## 0. Records and progress

| configuration | rep 1 (records / jobs) | rep 2 | rep 3 |
|---|---|---|---|
| V | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| A-P9 | 1416 / 1416 | 1386 / 1386 | 1386 / 1386 |
| A-P6 | 1336 / 1336 | 1306 / 1306 | 1306 / 1306 |
| A-P7 | 1202 / 1202 | 1172 / 1172 | 1172 / 1172 |
| A-P8 | 1078 / 1078 | 1048 / 1048 | 1048 / 1048 |
| A-pre | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| O-rsloan-span | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| O-dfs | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| O-sloan | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| O-dfs-shared-first | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| O-force | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| O-force-span | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| S-topo | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| scram | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| scram-cpp | 1458 / 1458 | 1458 / 1458 | 1458 / 1458 |
| praxis | 1332 / 1332 | 1332 / 1332 | 1332 / 1332 |
| praxis-best | 1332 / 1332 | 1332 / 1332 | 1332 / 1332 |
| storm-t | 1288 / 1288 | 1288 / 1288 | 1288 / 1288 |
| coyan | 1288 / 1288 | 1288 / 1288 | 1288 / 1288 |
| coyan-d4 | 1288 / 1288 | 1288 / 1288 | 1288 / 1288 |
| xfta | 1332 / 1332 | 1332 / 1332 | 1332 / 1332 |
| scram-size | 1458 / 1458 | – | – |

Records 88008 of 88008 jobs; duplicates 0. Decisions (configuration, tree): {'solved': 14992, 'timeout': 7684, 'error': 4497, 'memory': 3215, 'not run': 800, 'n/a': 888}. Interim decisions (fewer than the needed repetitions): 0.

## 1. Disturbances and rerun list (part main)

Windows (load.tsv foreign-process samples +-30 s; bench/results/rerun-2026-12/disturbances.md entries marked for a rerun): load.tsv 2026-12-03 02:51:20 root:100.0:unattended-upgr; load.tsv 2026-12-04 06:53:44 root:31.5:unattended-upgr; load.tsv 2026-12-04 08:26:11 root:100.0:unattended-upgr; load.tsv 2026-12-05 06:53:24 root:100.0:unattended-upgr; load.tsv 2026-12-06 06:03:15 root:100.0:unattended-upgr; rerun_disturbances.md: 2026-12-03 02:51:20 (one 30-s sample, window 02:50:50–02:51:50): root process un; rerun_disturbances.md: 2026-12-04 06:53:44 (one 30-s sample, window 06:53:14–06:54:14): root unattended; rerun_disturbances.md: 2026-12-04 08:26:11 (one 30-s sample, window 08:25:41–08:26:41): root unattended; rerun_disturbances.md: 2026-12-05 06:53:24 (one 30-s sample, window 06:52:54–06:53:54): root unattended; rerun_disturbances.md: 2026-12-06 06:03:15 (one 30-s sample, window 06:02:45–06:03:45): root unattended.

- Entries of rerun_disturbances.md: 9 (5 marked for a rerun).
- Tree-repetitions flagged: 45; replaced by their rerun (bench/results/rerun-2026-12/rerun-main): 45; still to rerun: 0.
- Rerun list: `bench/analysis/out/rerun-main-list.tsv` (0 units, 0 jobs) and `bench/analysis/out/rerun-main/jobs.json` (jobs.json with only these units, as final-srv/rerun-a). Run on the server like the final run's rerun.sh: copy jobs.json to bench/results/rerun-srv/rerun-main/ and start `fq.py run main bench/results/rerun-srv/rerun-main` with the same arguments as the part.

## 1. Disturbances and rerun list (part check)

Windows (load.tsv foreign-process samples +-30 s; bench/results/rerun-2026-12/disturbances.md entries marked for a rerun): rerun_disturbances.md: 2026-12-03 02:51:20 (one 30-s sample, window 02:50:50–02:51:50): root process un; rerun_disturbances.md: 2026-12-04 06:53:44 (one 30-s sample, window 06:53:14–06:54:14): root unattended; rerun_disturbances.md: 2026-12-04 08:26:11 (one 30-s sample, window 08:25:41–08:26:41): root unattended; rerun_disturbances.md: 2026-12-05 06:53:24 (one 30-s sample, window 06:52:54–06:53:54): root unattended; rerun_disturbances.md: 2026-12-06 06:03:15 (one 30-s sample, window 06:02:45–06:03:45): root unattended.

- Entries of rerun_disturbances.md: 9 (5 marked for a rerun).
- Tree-repetitions flagged: 0; replaced by their rerun (bench/results/rerun-2026-12/rerun-check): 0; still to rerun: 0.
- Rerun list: `bench/analysis/out/rerun-check-list.tsv` (0 units, 0 jobs) and `bench/analysis/out/rerun-check/jobs.json` (jobs.json with only these units, as final-srv/rerun-a). Run on the server like the final run's rerun.sh: copy jobs.json to bench/results/rerun-srv/rerun-check/ and start `fq.py run check bench/results/rerun-srv/rerun-check` with the same arguments as the part.

## 2. Adjudication (all 1,458 trees)

| configuration | returned | within 1e-4 | underflow | disagree | no indep. ref. | accepted |
|---|---|---|---|---|---|---|
| V | 904 | 543 | 0 | 0 | 361 | 904 |
| A-P9 | 642 | 501 | 0 | 0 | 141 | 642 |
| A-P6 | 758 | 430 | 0 | 0 | 328 | 758 |
| A-P7 | 645 | 327 | 0 | 0 | 318 | 645 |
| A-P8 | 521 | 247 | 0 | 0 | 274 | 521 |
| A-pre | 903 | 543 | 0 | 0 | 360 | 903 |
| O-rsloan-span | 884 | 541 | 0 | 0 | 343 | 884 |
| O-dfs | 769 | 543 | 0 | 0 | 226 | 769 |
| O-sloan | 860 | 542 | 0 | 0 | 318 | 860 |
| O-dfs-shared-first | 778 | 543 | 0 | 0 | 235 | 778 |
| O-force | 828 | 531 | 0 | 0 | 297 | 828 |
| O-force-span | 821 | 538 | 0 | 0 | 283 | 821 |
| S-topo | 764 | 543 | 0 | 0 | 221 | 764 |
| scram | 720 | 537 | 0 | 0 | 183 | 720 |
| scram-cpp | 717 | 536 | 0 | 0 | 181 | 717 |
| praxis | 513 | 512 | 0 | 0 | 1 | 513 |
| praxis-best | 519 | 518 | 0 | 0 | 1 | 519 |
| storm-t | 460 | 459 | 0 | 0 | 1 | 460 |
| coyan | 452 | 446 | 0 | 0 | 6 | 452 |
| coyan-d4 | 399 | 397 | 0 | 0 | 2 | 399 |
| xfta | 415 | 410 | 4 | 1 | 0 | 410 |
| scram-size | 720 | 720 | 0 | 0 | 0 | 720 |

- xfta `random_scram/random_186` (150 BE): underflow, value 0 vs reference 6.65133e-46 (Coyan+PRAXIS+SCRAM+Storm-dft+VibeFTA), rel. error 1
- xfta `random_scram/random_204` (150 BE): underflow, value 0 vs reference 4.43981e-48 (Coyan+PRAXIS+SCRAM+Storm-dft+VibeFTA), rel. error 1
- xfta `openpra-2to100k/ft-100-01-and` (100 BE): underflow, value 0 vs reference 1.95285e-133 (Coyan+PRAXIS+SCRAM+Storm-dft+VibeFTA), rel. error 1
- xfta `robotics-L/robo_L_low_4` (13674 BE): disagree, value 0.668867 vs reference 0.964457 (PRAXIS+SCRAM+Storm-dft+VibeFTA), rel. error 0.306
- xfta `fresh-openpra-2to100k/ft-100-01-and-s20261365` (100 BE): underflow, value 0 vs reference 1.17298e-134 (Coyan+PRAXIS+SCRAM+Storm-dft+VibeFTA), rel. error 1
- XFTA single-precision underflows (0 for a positive reference): 4 (`fresh-openpra-2to100k/ft-100-01-and-s20261365`, `openpra-2to100k/ft-100-01-and`, `random_scram/random_186`, `random_scram/random_204`).
- Trees with reference 0 (exact value below the double range; all returning tools print 0): `fresh-openpra-2to100k/ft-10000-01-and-s20261367`, `openpra-2to100k/ft-1000-01-and`, `openpra-2to100k/ft-10000-01-and`, `openpra-2to100k/ft-100000-01-and`.
- Conflicting consensus values: 0 .
- das9204: consensus of the tools 2.16942e-11 (families Coyan+PRAXIS+SCRAM+Storm-dft+VibeFTA+XFTA); value used in the tests 2.16942e-11 (published 6.07651e-08, replaced).
- Largest relative difference within tolerance: V 1.0e-10, A-P9 1.0e-10, A-P6 1.0e-10, A-P7 1.0e-10, A-P8 1.0e-10, A-pre 1.0e-10, O-rsloan-span 1.0e-10, O-dfs 1.0e-10, O-sloan 1.0e-10, O-dfs-shared-first 1.0e-10, O-force 1.0e-10, O-force-span 1.0e-10, S-topo 1.0e-10, scram 4.4e-06, scram-cpp 4.4e-06, praxis 1.1e-14, praxis-best 8.2e-15, storm-t 4.8e-10, coyan 3.3e-11, coyan-d4 3.3e-11, xfta 4.5e-05, scram-size 4.4e-06

## 3. Outcomes per tool (solved = accepted value; wrong = failed the cross-check)

### original (1122 trees)

| tool | solved | wrong | timeout | memory | error | n/a | of error: node budget | undecided |
|---|---|---|---|---|---|---|---|---|
| VibeFTA | 730 | 0 | 390 | 1 | 1 | 0 | 0 | 0 |
| SCRAM | 620 | 0 | 193 | 304 | 5 | 0 | 0 | 0 |
| SCRAM-CPP | 615 | 0 | 178 | 324 | 5 | 0 | 0 | 0 |
| PRAXIS | 465 | 0 | 53 | 503 | 7 | 94 | 0 | 0 |
| Storm-dft | 422 | 0 | 499 | 77 | 4 | 120 | 0 | 0 |
| Coyan | 415 | 0 | 570 | 17 | 0 | 120 | 0 | 0 |
| XFTA | 382 | 4 | 554 | 86 | 2 | 94 | 0 | 0 |
| PRAXIS (dfs-scram) | 470 | 0 | 48 | 503 | 7 | 94 | 0 | 0 |
| Coyan (d4) | 376 | 0 | 612 | 14 | 0 | 120 | 0 | 0 |
| any tool | 730 |  |  |  |  |  |  |  |

### CCF-expanded (94 trees)

| tool | solved | wrong | timeout | memory | error | n/a | of error: node budget | undecided |
|---|---|---|---|---|---|---|---|---|
| VibeFTA | 70 | 0 | 24 | 0 | 0 | 0 | 0 | 0 |
| SCRAM | 37 | 0 | 15 | 42 | 0 | 0 | 0 | 0 |
| SCRAM-CPP | 37 | 0 | 11 | 46 | 0 | 0 | 0 | 0 |
| PRAXIS | 7 | 0 | 3 | 84 | 0 | 0 | 0 | 0 |
| Storm-dft | 7 | 0 | 83 | 4 | 0 | 0 | 0 | 0 |
| Coyan | 13 | 0 | 81 | 0 | 0 | 0 | 0 | 0 |
| XFTA | 3 | 0 | 90 | 1 | 0 | 0 | 0 | 0 |
| PRAXIS (dfs-scram) | 7 | 0 | 0 | 87 | 0 | 0 | 0 | 0 |
| Coyan (d4) | 2 | 0 | 88 | 4 | 0 | 0 | 0 | 0 |
| any tool | 70 |  |  |  |  |  |  |  |

### fresh (242 trees)

| tool | solved | wrong | timeout | memory | error | n/a | of error: node budget | undecided |
|---|---|---|---|---|---|---|---|---|
| VibeFTA | 104 | 0 | 136 | 2 | 0 | 0 | 0 | 0 |
| SCRAM | 63 | 0 | 67 | 112 | 0 | 0 | 0 | 0 |
| SCRAM-CPP | 65 | 0 | 59 | 118 | 0 | 0 | 0 | 0 |
| PRAXIS | 41 | 0 | 4 | 164 | 1 | 32 | 0 | 0 |
| Storm-dft | 31 | 0 | 134 | 27 | 0 | 50 | 0 | 0 |
| Coyan | 24 | 0 | 161 | 7 | 0 | 50 | 0 | 0 |
| XFTA | 25 | 1 | 161 | 23 | 0 | 32 | 0 | 0 |
| PRAXIS (dfs-scram) | 42 | 0 | 4 | 163 | 1 | 32 | 0 | 0 |
| Coyan (d4) | 21 | 0 | 161 | 10 | 0 | 50 | 0 | 0 |
| any tool | 104 |  |  |  |  |  |  |  |

### Original trees per set (solved)

| tool | core (308) | Wang (200) | NCSU (261) | OpenPRA (293) | robotics (60) | all |
|---|---|---|---|---|---|---|
| VibeFTA | 294 | 169 | 146 | 78 | 43 | 730 |
| SCRAM | 293 | 139 | 94 | 62 | 32 | 620 |
| SCRAM-CPP | 292 | 136 | 94 | 61 | 32 | 615 |
| PRAXIS | 286 | 59 | 33 | 56 | 31 | 465 |
| Storm-dft | 247 | 60 | 34 | 56 | 25 | 422 |
| Coyan | 277 | 32 | 28 | 58 | 20 | 415 |
| XFTA | 237 | 49 | 26 | 50 | 20 | 382 |

- original: V only solver of 100 trees; competitors solve 0 trees V does not.
- CCF-expanded: V only solver of 33 trees; competitors solve 0 trees V does not.
- fresh: V only solver of 34 trees; competitors solve 0 trees V does not.

## 4. CCF originals vs CCF-expanded instances

Pairs: 126 (94 original-set, 32 fresh). Outcome original -> expanded per tool:

| tool | solved original | solved expanded | n/a original | both | bit-identical | max rel. diff. | time expanded / original | outcome original->expanded |
|---|---|---|---|---|---|---|---|---|
| VibeFTA | 90 | 90 | 0 | 90 | 90 | 0.0e+00 | 0.99 [0.97, 1] (90) | solved->solved 90, timeout->timeout 36 |
| SCRAM | 46 | 46 | 0 | 46 | 46 | 0.0e+00 | 0.9 [0.84, 0.95] (46) | memory->memory 57, solved->solved 46, timeout->timeout 19, timeout->memory 2, memory->timeout 2 |
| SCRAM-CPP | 47 | 47 | 0 | 47 | 47 | 0.0e+00 | 0.99 [0.95, 1] (47) | memory->memory 62, solved->solved 47, timeout->timeout 13, memory->timeout 2, timeout->memory 2 |
| PRAXIS | 0 | 10 | 126 | 0 | 0 | – | – | n/a->memory 112, n/a->solved 10, n/a->timeout 4 |
| PRAXIS (dfs-scram) | 0 | 11 | 126 | 0 | 0 | – | – | n/a->memory 115, n/a->solved 11 |
| Storm-dft | 0 | 11 | 126 | 0 | 0 | – | – | n/a->timeout 108, n/a->solved 11, n/a->memory 7 |
| Coyan | 0 | 15 | 126 | 0 | 0 | – | – | n/a->timeout 111, n/a->solved 15 |
| Coyan (d4) | 0 | 4 | 126 | 0 | 0 | – | – | n/a->timeout 116, n/a->memory 6, n/a->solved 4 |
| XFTA | 0 | 4 | 126 | 0 | 0 | – | – | n/a->timeout 120, n/a->solved 4, n/a->memory 2 |

- Competitor values on the expanded trees vs V on the original: 148 of 148 agree within 1e-4.

## 5. Trees solved within a compute-time limit

### original (1122 trees)

| tool | 1 ms | 10 ms | 0.1 s | 1 s | 10 s | 60 s |
|---|---|---|---|---|---|---|
| VibeFTA | 270 | 488 | 600 | 649 | 696 | 730 |
| SCRAM | 271 | 430 | 521 | 569 | 601 | 620 |
| SCRAM-CPP | 207 | 388 | 509 | 563 | 600 | 615 |
| PRAXIS | 189 | 293 | 341 | 400 | 447 | 465 |
| Storm-dft | 24 | 93 | 264 | 325 | 406 | 422 |
| Coyan | 0 | 52 | 309 | 366 | 398 | 415 |
| XFTA | 258 | 271 | 310 | 350 | 374 | 382 |

Trees all main tools solve: 330; median compute time there: VibeFTA 0.591 ms, SCRAM 0.415 ms, SCRAM-CPP 0.869 ms, PRAXIS 0.907 ms, Storm-dft 18.9 ms, Coyan 14.4 ms, XFTA 0 ms.

### CCF-expanded (94 trees)

| tool | 1 ms | 10 ms | 0.1 s | 1 s | 10 s | 60 s |
|---|---|---|---|---|---|---|
| VibeFTA | 1 | 5 | 37 | 47 | 61 | 70 |
| SCRAM | 1 | 13 | 18 | 28 | 33 | 37 |
| SCRAM-CPP | 0 | 9 | 18 | 26 | 33 | 37 |
| PRAXIS | 0 | 0 | 1 | 3 | 5 | 7 |
| Storm-dft | 0 | 0 | 0 | 2 | 5 | 7 |
| Coyan | 0 | 0 | 1 | 4 | 8 | 13 |
| XFTA | 0 | 0 | 1 | 3 | 3 | 3 |

Trees all main tools solve: 2; median compute time there: VibeFTA 3.52 ms, SCRAM 0.909 ms, SCRAM-CPP 2.12 ms, PRAXIS 106 ms, Storm-dft 888 ms, Coyan 212 ms, XFTA 70 ms.

### fresh (242 trees)

| tool | 1 ms | 10 ms | 0.1 s | 1 s | 10 s | 60 s |
|---|---|---|---|---|---|---|
| VibeFTA | 16 | 36 | 54 | 82 | 100 | 104 |
| SCRAM | 19 | 30 | 37 | 47 | 56 | 63 |
| SCRAM-CPP | 8 | 29 | 35 | 46 | 56 | 65 |
| PRAXIS | 8 | 21 | 24 | 29 | 36 | 41 |
| Storm-dft | 0 | 2 | 12 | 18 | 28 | 31 |
| Coyan | 0 | 1 | 9 | 16 | 22 | 24 |
| XFTA | 16 | 18 | 22 | 23 | 24 | 25 |

Trees all main tools solve: 17; median compute time there: VibeFTA 0.778 ms, SCRAM 0.524 ms, SCRAM-CPP 1.24 ms, PRAXIS 2.13 ms, Storm-dft 56.5 ms, Coyan 131 ms, XFTA 0 ms.

### all (1458 trees)

| tool | 1 ms | 10 ms | 0.1 s | 1 s | 10 s | 60 s |
|---|---|---|---|---|---|---|
| VibeFTA | 287 | 529 | 691 | 778 | 857 | 904 |
| SCRAM | 291 | 473 | 576 | 644 | 690 | 720 |
| SCRAM-CPP | 215 | 426 | 562 | 635 | 689 | 717 |
| PRAXIS | 197 | 314 | 366 | 432 | 488 | 513 |
| Storm-dft | 24 | 95 | 276 | 345 | 439 | 460 |
| Coyan | 0 | 53 | 319 | 386 | 428 | 452 |
| XFTA | 274 | 289 | 333 | 376 | 401 | 410 |

Trees all main tools solve: 349; median compute time there: VibeFTA 0.598 ms, SCRAM 0.426 ms, SCRAM-CPP 0.879 ms, PRAXIS 0.956 ms, Storm-dft 21 ms, Coyan 14.5 ms, XFTA 0 ms.

## 6. Compute-time ratio tool / V (geometric mean of per-tree ratios, 95 % bootstrap CI, n)

Above 1: VibeFTA faster. Trees both accept; XFTA only where its clock shows >= 10 ms.

### original

| tool / V | all | < 300 | 300–999 | >= 1000 |
|---|---|---|---|---|
| SCRAM | 1.6 [1.5, 1.9] (620) | 1.1 [0.96, 1.2] (374) | 4.2 [3.3, 5.5] (201) | 1 [0.59, 1.9] (45) |
| SCRAM-CPP | 3 [2.7, 3.4] (615) | 2.1 [1.9, 2.3] (373) | 6.9 [5.4, 8.8] (198) | 1.8 [1.1, 3] (44) |
| PRAXIS | 6.1 [4.9, 7.7] (465) | 2.5 [2.1, 3] (346) | 1.5e+02 [93, 2.2e+02] (84) | 20 [13, 34] (35) |
| Storm-dft | 55 [47, 67] (422) | 38 [32, 45] (322) | 4.2e+02 [2.9e+02, 6.2e+02] (77) | 11 [6, 21] (23) |
| Coyan | 42 [36, 49] (415) | 36 [32, 41] (312) | 1.9e+02 [1.1e+02, 3.2e+02] (64) | 12 [6.7, 23] (39) |
| XFTA | 90 [64, 1.3e+02] (124) | 49 [32, 80] (68) | 2.3e+02 [1.3e+02, 4e+02] (42) | 95 [45, 1.9e+02] (14) |

### CCF-expanded

| tool / V | all | < 300 | 300–999 | >= 1000 |
|---|---|---|---|---|
| SCRAM | 2.6 [1, 6.9] (37) | – | 1.9 [0.53, 8.2] (12) | 3.1 [0.9, 11] (25) |
| SCRAM-CPP | 4.5 [1.8, 11] (37) | – | 3.4 [1, 13] (12) | 5.1 [1.6, 17] (25) |
| PRAXIS | 1.3e+02 [41, 4.9e+02] (7) | – | 78 [32, 2.5e+02] (6) | – |
| Storm-dft | 2.6e+02 [1.4e+02, 4.8e+02] (7) | – | 2.1e+02 [1.2e+02, 3.5e+02] (6) | – |
| Coyan | 1.8e+02 [81, 4.1e+02] (13) | – | 1.4e+02 [51, 4.3e+02] (5) | 2e+02 [74, 6e+02] (8) |
| XFTA | 41 [18, 1.2e+02] (3) | – | 41 [18, 1.2e+02] (3) | – |

### fresh

| tool / V | all | < 300 | 300–999 | >= 1000 |
|---|---|---|---|---|
| SCRAM | 3.3 [1.9, 6] (63) | 1.5 [0.82, 3.2] (26) | 7.1 [2.7, 20] (20) | 4.5 [1.3, 15] (17) |
| SCRAM-CPP | 5.8 [3.5, 9.6] (65) | 3.2 [1.8, 6.6] (27) | 11 [4.5, 30] (20) | 6.8 [2.2, 20] (18) |
| PRAXIS | 7.3 [4.1, 13] (41) | 2.7 [1.7, 4.8] (21) | 33 [8.9, 1.1e+02] (10) | 13 [4.6, 33] (10) |
| Storm-dft | 68 [44, 1.1e+02] (31) | 57 [38, 84] (15) | 1.4e+02 [68, 3.4e+02] (8) | 45 [15, 1.7e+02] (8) |
| Coyan | 87 [46, 1.7e+02] (24) | 77 [39, 1.6e+02] (16) | 1.6e+02 [84, 4.1e+02] (4) | 73 [3.7, 6.7e+02] (4) |
| XFTA | 42 [15, 1.4e+02] (9) | 17 [12, 25] (3) | 20 [8, 86] (3) | 2.2e+02 [19, 2.1e+03] (3) |

### all

| tool / V | all | < 300 | 300–999 | >= 1000 |
|---|---|---|---|---|
| SCRAM | 1.8 [1.6, 2.1] (720) | 1.1 [0.98, 1.2] (400) | 4.2 [3.3, 5.5] (233) | 1.9 [1.1, 3.3] (87) |
| SCRAM-CPP | 3.3 [2.9, 3.7] (717) | 2.1 [1.9, 2.4] (400) | 6.9 [5.5, 8.8] (230) | 3.2 [2, 5.2] (87) |
| PRAXIS | 6.5 [5.3, 8] (513) | 2.5 [2.1, 3] (367) | 1.2e+02 [80, 1.9e+02] (100) | 20 [13, 33] (46) |
| Storm-dft | 57 [48, 68] (460) | 39 [33, 46] (337) | 3.7e+02 [2.6e+02, 5e+02] (91) | 18 [9.8, 36] (32) |
| Coyan | 45 [39, 53] (452) | 37 [33, 42] (328) | 1.8e+02 [1.1e+02, 3e+02] (73) | 21 [12, 41] (51) |
| XFTA | 84 [60, 1.2e+02] (136) | 47 [31, 76] (71) | 1.8e+02 [1.1e+02, 2.9e+02] (48) | 1.1e+02 [56, 2.3e+02] (17) |

### By tree set

| tool / V | core | Wang | NCSU | OpenPRA | robotics | CCF-expanded | fresh |
|---|---|---|---|---|---|---|---|
| SCRAM | 1.2 [1.1, 1.3] (293) | 2.9 [2.3, 3.7] (139) | 4.1 [2.5, 6.8] (94) | 0.76 [0.53, 1.1] (62) | 1 [0.67, 1.7] (32) | 2.6 [1, 6.9] (37) | 3.3 [1.9, 6] (63) |
| SCRAM-CPP | 2.3 [2.1, 2.5] (292) | 4.9 [4, 6.1] (136) | 6.8 [4.2, 11] (94) | 1.3 [0.96, 1.9] (61) | 2 [1.4, 3.2] (32) | 4.5 [1.8, 11] (37) | 5.8 [3.5, 9.6] (65) |
| PRAXIS | 3.2 [2.6, 4] (286) | 59 [30, 1.2e+02] (59) | 37 [14, 91] (33) | 4.4 [2.7, 7.6] (56) | 8.3 [3.6, 20] (31) | 1.3e+02 [41, 4.9e+02] (7) | 7.3 [4.1, 13] (41) |
| Storm-dft | 42 [35, 51] (247) | 3.1e+02 [2.1e+02, 4.6e+02] (60) | 2.6e+02 [1.5e+02, 4.3e+02] (34) | 12 [7.1, 20] (56) | 56 [33, 1e+02] (25) | 2.6e+02 [1.4e+02, 4.8e+02] (7) | 68 [44, 1.1e+02] (31) |
| Coyan | 33 [28, 40] (277) | 1.2e+02 [78, 2e+02] (32) | 1.6e+02 [63, 4.2e+02] (28) | 26 [19, 36] (58) | 1e+02 [46, 2.3e+02] (20) | 1.8e+02 [81, 4.1e+02] (13) | 87 [46, 1.7e+02] (24) |
| XFTA | 71 [41, 1.3e+02] (42) | 73 [38, 1.4e+02] (38) | 2.1e+02 [79, 5.7e+02] (16) | 1.1e+02 [56, 2.2e+02] (23) | 85 [23, 8.7e+02] (5) | 41 [18, 1.2e+02] (3) | 42 [15, 1.4e+02] (9) |

### SCRAM / V: leave one set out, and family-clustered bootstrap

| trees | all | < 300 | 300–999 | >= 1000 |
|---|---|---|---|---|
| none left out | 1.8 [1.6, 2.1] (720) | 1.1 [0.98, 1.2] (400) | 4.2 [3.3, 5.5] (233) | 1.9 [1.1, 3.3] (87) |
| without core | 2.4 [2, 3] (427) | 1.3 [1.1, 1.7] (173) | 4.8 [3.5, 6.5] (183) | 1.7 [0.88, 3.3] (71) |
| without Wang | 1.6 [1.4, 1.9] (581) | 1 [0.92, 1.2] (346) | 4.2 [3, 5.9] (148) | 1.9 [1.1, 3.3] (87) |
| without NCSU | 1.6 [1.4, 1.8] (626) | 1.1 [0.98, 1.2] (359) | 3.2 [2.5, 4.1] (181) | 1.9 [1.1, 3.3] (86) |
| without OpenPRA | 1.9 [1.7, 2.2] (658) | 1.1 [0.95, 1.2] (363) | 4.6 [3.6, 5.9] (226) | 3 [1.7, 5.4] (69) |
| without robotics | 1.8 [1.6, 2.1] (688) | 1.1 [0.98, 1.2] (385) | 4.5 [3.5, 5.8] (226) | 1.9 [1, 3.4] (77) |
| without CCF-expanded | 1.8 [1.6, 2] (683) | 1.1 [0.98, 1.2] (400) | 4.4 [3.4, 5.8] (221) | 1.5 [0.9, 2.7] (62) |
| without fresh | 1.7 [1.5, 1.9] (657) | 1.1 [0.96, 1.2] (374) | 4 [3.1, 5.3] (213) | 1.5 [0.86, 2.7] (70) |

| set | BE bin | tree bootstrap | family-clustered |
|---|---|---|---|
| original | all | 1.6 [1.5, 1.9] (620) | 1.6 [0.94, 2.6] (620) |
| original | < 300 | 1.1 [0.96, 1.2] (374) | 1.1 [0.84, 1.5] (374) |
| original | 300–999 | 4.2 [3.3, 5.5] (201) | 4.2 [1.5, 7] (201) |
| original | >= 1000 | 1 [0.59, 1.9] (45) | 1 [0.41, 2.3] (45) |
| fresh | all | 3.3 [1.9, 6] (63) | 3.3 [1.6, 6.5] (63) |
| fresh | < 300 | 1.5 [0.82, 3.2] (26) | 1.5 [0.81, 5] (26) |
| fresh | 300–999 | 7.1 [2.7, 20] (20) | 7.1 [1.3, 20] (20) |
| fresh | >= 1000 | 4.5 [1.3, 15] (17) | 4.5 [1.1, 12] (17) |
| all | all | 1.8 [1.6, 2.1] (720) | 1.8 [1.1, 2.6] (720) |
| all | < 300 | 1.1 [0.98, 1.2] (400) | 1.1 [0.86, 1.5] (400) |
| all | 300–999 | 4.2 [3.3, 5.5] (233) | 4.2 [2, 6.7] (233) |
| all | >= 1000 | 1.9 [1.1, 3.3] (87) | 1.9 [0.74, 3.5] (87) |

## 7. Held-out check: fresh vs original trees

Groups match the generator families (NCSU, NCSU-CCF, OpenPRA c1/c7/2to100k/voter/ccf, robotics S-XL); trees = trees of the group with V and SCRAM decided (all trees once the run is complete); shares = solved / trees; "fresh / orig. ratio" = GM(SCRAM/V) on fresh / GM on original, 95 % CI by independent bootstrap; ccfx = CCF-expanded versions.

| group | orig. trees | V solved | SCRAM solved | SCRAM/V orig. | fresh trees | V solved | SCRAM solved | any competitor | SCRAM/V fresh | fresh / orig. ratio |
|---|---|---|---|---|---|---|---|---|---|---|
| ccfx | 94 | 70 (74 %) | 37 (39 %) | 2.6 [1, 6.9] (37) | 32 | 20 (62 %) | 9 (28 %) | 10 (31 %) | 5.1 [1.2, 23] (9) | 1.9 [0.35, 12] (9) |
| ncsu | 171 | 80 (47 %) | 59 (35 %) | 4.5 [2.4, 8.7] (59) | 60 | 22 (37 %) | 15 (25 %) | 15 (25 %) | 7.5 [2.3, 29] (15) | 1.7 [0.44, 6.5] (15) |
| ncsu-ccf | 90 | 66 (73 %) | 35 (39 %) | 3.6 [1.4, 9] (35) | 30 | 19 (63 %) | 8 (27 %) | 9 (30 %) | 4.8 [0.95, 25] (8) | 1.3 [0.23, 8.2] (8) |
| openpra-2to100k | 50 | 26 (52 %) | 23 (46 %) | 0.6 [0.32, 1.2] (23) | 16 | 9 (56 %) | 8 (50 %) | 8 (50 %) | 0.65 [0.14, 4] (8) | 1.1 [0.2, 7.2] (8) |
| openpra-c1 | 99 | 7 (7 %) | 4 (4 %) | 3.9 [2.4, 6.5] (4) | 30 | 2 (7 %) | 1 (3 %) | 1 (3 %) | – | – |
| openpra-c7 | 99 | 7 (7 %) | 4 (4 %) | 6.8 [2, 34] (4) | 30 | 3 (10 %) | 2 (7 %) | 2 (7 %) | – | – |
| openpra-ccf | 8 | 7 (88 %) | 4 (50 %) | 0.31 [0.08, 1.2] (4) | 4 | 2 (50 %) | 2 (50 %) | 2 (50 %) | – | – |
| openpra-voter | 8 | 2 (25 %) | 2 (25 %) | – | 4 | 0 (0 %) | 0 (0 %) | 0 (0 %) | – | – |
| robotics-L | 15 | 7 (47 %) | 4 (27 %) | 2.8 [0.26, 38] (4) | 9 | 4 (44 %) | 1 (11 %) | 2 (22 %) | – | – |
| robotics-M | 15 | 14 (93 %) | 12 (80 %) | 1.1 [0.58, 2.8] (12) | 9 | 9 (100 %) | 7 (78 %) | 9 (100 %) | 4.4 [1.2, 15] (7) | 4 [0.83, 17] (7) |
| robotics-S | 15 | 15 (100 %) | 15 (100 %) | 0.78 [0.71, 0.86] (15) | 9 | 9 (100 %) | 9 (100 %) | 9 (100 %) | 0.77 [0.69, 0.86] (9) | 0.98 [0.84, 1.1] (9) |
| robotics-XL | 15 | 7 (47 %) | 1 (7 %) | – | 9 | 5 (56 %) | 1 (11 %) | 3 (33 %) | – | – |
| all matched | 679 | 308 (45 %) | 200 (29 %) | 2.4 [1.7, 3.3] (200) | 242 | 104 (43 %) | 63 (26 %) | 70 (29 %) | 3.3 [1.9, 5.9] (63) | 1.4 [0.73, 2.8] (63) |

## 8. Fastest tool per tree

Fastest by more than the margin, else tie; PRAXIS and Coyan with the better of their two settings; XFTA readings of 0.00 s (< 10 ms) leave XFTA out of that tree, "XFTA possibly fastest" = all others > 10 ms.

### original

| margin | 10 % | 5 % | 25 % | 10 % and 0.1 ms |
|---|---|---|---|---|
| VibeFTA, faster | 261 | 272 | 217 | 253 |
| SCRAM, faster | 260 | 271 | 164 | 223 |
| SCRAM-CPP, faster | 1 | 1 | 1 | 1 |
| PRAXIS, faster | 54 | 62 | 39 | 6 |
| Storm-dft, faster | 0 | 0 | 0 | 0 |
| Coyan, faster | 0 | 0 | 0 | 0 |
| XFTA, faster | 0 | 0 | 0 | 0 |
| VibeFTA, only solver | 100 | 100 | 100 | 100 |
| other tool, only solver | 0 | 0 | 0 | 0 |
| tie | 54 | 24 | 209 | 147 |
| XFTA possibly fastest | 0 | 0 | 0 | 0 |
| no tool | 392 | 392 | 392 | 392 |

### CCF-expanded

| margin | 10 % | 5 % | 25 % | 10 % and 0.1 ms |
|---|---|---|---|---|
| VibeFTA, faster | 19 | 19 | 19 | 19 |
| SCRAM, faster | 18 | 18 | 16 | 18 |
| SCRAM-CPP, faster | 0 | 0 | 0 | 0 |
| PRAXIS, faster | 0 | 0 | 0 | 0 |
| Storm-dft, faster | 0 | 0 | 0 | 0 |
| Coyan, faster | 0 | 0 | 0 | 0 |
| XFTA, faster | 0 | 0 | 0 | 0 |
| VibeFTA, only solver | 33 | 33 | 33 | 33 |
| other tool, only solver | 0 | 0 | 0 | 0 |
| tie | 0 | 0 | 2 | 0 |
| XFTA possibly fastest | 0 | 0 | 0 | 0 |
| no tool | 24 | 24 | 24 | 24 |

### fresh

| margin | 10 % | 5 % | 25 % | 10 % and 0.1 ms |
|---|---|---|---|---|
| VibeFTA, faster | 36 | 36 | 35 | 36 |
| SCRAM, faster | 29 | 29 | 22 | 27 |
| SCRAM-CPP, faster | 0 | 0 | 0 | 0 |
| PRAXIS, faster | 2 | 2 | 1 | 1 |
| Storm-dft, faster | 0 | 0 | 0 | 0 |
| Coyan, faster | 0 | 0 | 0 | 0 |
| XFTA, faster | 0 | 0 | 0 | 0 |
| VibeFTA, only solver | 34 | 34 | 34 | 34 |
| other tool, only solver | 0 | 0 | 0 | 0 |
| tie | 3 | 3 | 12 | 6 |
| XFTA possibly fastest | 0 | 0 | 0 | 0 |
| no tool | 138 | 138 | 138 | 138 |

### all

| margin | 10 % | 5 % | 25 % | 10 % and 0.1 ms |
|---|---|---|---|---|
| VibeFTA, faster | 316 | 327 | 271 | 308 |
| SCRAM, faster | 307 | 318 | 202 | 268 |
| SCRAM-CPP, faster | 1 | 1 | 1 | 1 |
| PRAXIS, faster | 56 | 64 | 40 | 7 |
| Storm-dft, faster | 0 | 0 | 0 | 0 |
| Coyan, faster | 0 | 0 | 0 | 0 |
| XFTA, faster | 0 | 0 | 0 | 0 |
| VibeFTA, only solver | 167 | 167 | 167 | 167 |
| other tool, only solver | 0 | 0 | 0 | 0 |
| tie | 57 | 27 | 223 | 153 |
| XFTA possibly fastest | 0 | 0 | 0 | 0 |
| no tool | 554 | 554 | 554 | 554 |

## 9. Ablation: one switch off vs V

Paired repetitions; ratio = switch off / V (above 1: slower without the switch); lost = V solves, switch-off not; peak = median ratio of BDD peak nodes; prob = max. relative difference (tolerance 1e-9).

- A-P9 verification trees (switch does not act, rep 1): 30 of 30 identical.
- A-P6 verification trees (switch does not act, rep 1): 30 of 30 identical.
- A-P7 verification trees (switch does not act, rep 1): 30 of 30 identical.
- A-P8 verification trees (switch does not act, rep 1): 30 of 30 identical.
| switch off | tree population | trees | decided | V solved | off solved | lost | gained | ratio off / V | peak nodes | prob |
|---|---|---|---|---|---|---|---|---|---|---|
| P9 off | original+CCF-exp., acting | 1144 | 1144 | 728 | 541 | 187 | 0 | 4.1 [3.4, 4.9] (541) | 8.15 | 1.3e-14 |
| P9 off | fresh, all | 242 | 242 | 104 | 71 | 34 | 1 | 2.6 [1.7, 4.2] (70) | 2.94 | 8.1e-15 |
| P9 off | fresh, acting | 240 | 240 | 103 | 70 | 34 | 1 | 2.7 [1.8, 4.2] (69) | 2.95 | 8.1e-15 |
| P6 off | original+CCF-exp., acting | 1064 | 1064 | 648 | 625 | 27 | 4 | 1.4 [1.3, 1.4] (621) | 2.49 | 8.3e-14 |
| P6 off | fresh, all | 242 | 242 | 104 | 103 | 3 | 2 | 1.8 [1.4, 2.2] (101) | 2.09 | 5.8e-15 |
| P6 off | fresh, acting | 102 | 102 | 99 | 98 | 3 | 2 | 1.8 [1.5, 2.3] (96) | 2.15 | 5.8e-15 |
| P7 off | original+CCF-exp., acting | 930 | 930 | 514 | 508 | 10 | 4 | 1.2 [1.1, 1.3] (504) | 1.08 | 1.2e-13 |
| P7 off | fresh, all | 242 | 242 | 104 | 107 | 0 | 3 | 1.2 [1, 1.4] (104) | 1.02 | 1.4e-14 |
| P7 off | fresh, acting | 224 | 224 | 87 | 90 | 0 | 3 | 1.2 [1, 1.5] (87) | 1.15 | 1.4e-14 |
| P8 off | original+CCF-exp., acting | 806 | 806 | 390 | 387 | 6 | 3 | 0.94 [0.89, 0.99] (384) | 1 | 8.5e-15 |
| P8 off | fresh, all | 242 | 242 | 104 | 104 | 0 | 0 | 1 [0.95, 1.1] (104) | 1 | 4.0e-15 |
| P8 off | fresh, acting | 200 | 200 | 63 | 63 | 0 | 0 | 1.1 [0.94, 1.2] (63) | 1 | 4.0e-15 |
| round-1 preprocessing | original+CCF-exp., acting | 1216 | 1216 | 800 | 799 | 1 | 0 | 2.3 [2.1, 2.6] (799) | 1 | 1.3e-14 |
| round-1 preprocessing | fresh, all | 242 | 242 | 104 | 104 | 0 | 0 | 1.7 [1.4, 2.1] (104) | 1 | 1.0e-14 |

## 10. Single orders and the SCRAM order vs the race (V)

| configuration | solved orig. | solved CCF-exp. | solved fresh | decided | lost vs V | gained vs V | ratio / V | peak nodes / V |
|---|---|---|---|---|---|---|---|---|
| V (race) | 730 | 70 | 104 |  |  |  |  |  |
| rsloan-span only | 718 | 66 | 100 | 1458 | 24 | 4 | 0.88 [0.85, 0.9] (880) | 1 |
| dfs only | 647 | 42 | 80 | 1458 | 136 | 1 | 1.5 [1.4, 1.7] (768) | 1.34 |
| sloan only | 701 | 62 | 97 | 1458 | 45 | 1 | 1 [1, 1.1] (859) | 1.08 |
| dfs-shared-first only | 651 | 44 | 83 | 1458 | 127 | 1 | 1.5 [1.4, 1.7] (777) | 1.31 |
| force only | 680 | 60 | 88 | 1458 | 77 | 1 | 1.4 [1.3, 1.5] (827) | 1.28 |
| force-span only | 676 | 63 | 82 | 1458 | 84 | 1 | 1.3 [1.2, 1.4] (820) | 1.06 |
| SCRAM order (topo) | 645 | 41 | 78 | 1458 | 141 | 1 | 1.6 [1.5, 1.8] (763) | 1.6 |
| best single order per tree |  |  |  |  | 0 | 6 | 0.72 [0.7, 0.74] (904) (best / V) |  |

## 11. SCRAM order in VibeFTA (S-topo) vs V vs SCRAM; BDD sizes

Solved: V 904, S-topo 764, SCRAM 720 (all sets). S-topo / SCRAM 0.85 [0.78, 0.93] (711); S-topo / V 1.6 [1.5, 1.8] (763); SCRAM / V 1.8 [1.6, 2.1] (720).

Definitions. SCRAM (scram-size: SCRAM 0.16.2 with --verbosity 7, repetition 1, same input and limits as `scram`): bdd_vertices_created = "# of BDD vertices created" (all vertices made during the BDD construction); bdd_ite = "# of ITE in BDD" (if-then-else nodes of the final BDD). VibeFTA (record field stats, median over solved repetitions): bddNodesCreated = BDD nodes created in all module builds; bddPeakNodes = peak number of live BDD nodes; circuitNodes = nodes of the final module BDDs summed (the frozen circuit). Ratios = VibeFTA count / SCRAM count per tree (trees both solve); below 1 = VibeFTA smaller.

| VibeFTA count | SCRAM count | trees | median ratio | GM ratio | VibeFTA smaller |
|---|---|---|---|---|---|
| S-topo bddNodesCreated | SCRAM bdd_vertices_created | 711 | 0.878 | 0.697 [0.639, 0.759] (711) | 512 |
| S-topo bddNodesCreated | SCRAM bdd_ite | 711 | 1.73 | 1.93 [1.8, 2.07] (711) | 91 |
| V bddNodesCreated | SCRAM bdd_vertices_created | 720 | 0.644 | 0.308 [0.276, 0.346] (720) | 686 |
| V bddNodesCreated | SCRAM bdd_ite | 720 | 1.45 | 0.849 [0.768, 0.94] (720) | 229 |
| S-topo circuitNodes | SCRAM bdd_vertices_created | 711 | 0.442 | 0.332 [0.303, 0.364] (711) | 659 |
| S-topo circuitNodes | SCRAM bdd_ite | 711 | 0.915 | 0.92 [0.861, 0.982] (711) | 450 |
| V circuitNodes | SCRAM bdd_vertices_created | 720 | 0.31 | 0.146 [0.13, 0.166] (720) | 717 |
| V circuitNodes | SCRAM bdd_ite | 720 | 0.798 | 0.403 [0.363, 0.447] (720) | 610 |
| S-topo bddPeakNodes | SCRAM bdd_vertices_created | 711 | 0.554 | 0.398 [0.351, 0.45] (711) | 578 |
| S-topo bddPeakNodes | SCRAM bdd_ite | 711 | 1.26 | 1.1 [0.988, 1.23] (711) | 292 |
| V bddPeakNodes | SCRAM bdd_vertices_created | 720 | 0.227 | 0.145 [0.128, 0.165] (720) | 702 |
| V bddPeakNodes | SCRAM bdd_ite | 720 | 0.575 | 0.399 [0.353, 0.448] (720) | 503 |

## 12. Time breakdown of V

| class (V compute) | trees | median | preprocessing | heuristic race | BDD build | model + evaluation | not attributed |
|---|---|---|---|---|---|---|---|
| < 2 ms | 355 | 0.585 ms | 74.1 % | 0.0 % | 10.7 % | 7.5 % | 7.7 % |
| 2–20 ms | 228 | 5.57 ms | 68.9 % | 2.7 % | 23.1 % | 2.3 % | 3.1 % |
| 20 ms–1 s | 195 | 88.8 ms | 36.7 % | 26.8 % | 33.0 % | 0.8 % | 2.6 % |
| > 1 s | 126 | 7.89e+03 ms | 8.9 % | 40.3 % | 49.3 % | 0.4 % | 1.2 % |

## 13. Peak memory (RSS) per tool and outcome

Every undisturbed repetition; cells: repetitions: median / 90th percentile / max in GiB (2^30 bytes); limit 6 GiB.

| tool | solved | timeout | memory | error | node budget |
|---|---|---|---|---|---|
| VibeFTA | 2713: 0.01 / 0.40 / 4.62 | 1648: 3.31 / 3.44 / 5.82 | 8: 5.99 / 5.99 / 5.99 | 3: 0.01 / 0.01 / 0.01 | 2: 3.36 / 3.45 / 3.47 |
| SCRAM | 2161: 0.02 / 0.25 / 4.99 | 854: 5.00 / 5.84 / 5.99 | 1344: 5.99 / 5.99 / 5.99 | 15: 0.14 / 0.23 / 0.23 | – |
| SCRAM-CPP | 2150: 0.01 / 0.23 / 5.55 | 760: 4.24 / 5.79 / 5.99 | 1449: 5.99 / 5.99 / 5.99 | 15: 0.14 / 0.22 / 0.22 | – |
| PRAXIS | 1539: 0.01 / 0.50 / 5.54 | 188: 5.21 / 5.40 / 5.99 | 2245: 5.99 / 5.99 / 5.99 | 24: 0.35 / 2.94 / 3.93 | – |
| Storm-dft | 1378: 0.12 / 2.92 / 5.75 | 2150: 3.78 / 3.79 / 4.57 | 324: 3.79 / 3.79 / 6.02 | 12: 0.10 / 0.12 / 0.12 | – |
| Coyan | 1355: 0.01 / 0.13 / 3.03 | 2438: 0.01 / 0.02 / 4.05 | 71: 5.98 / 5.98 / 5.98 | – | – |
| XFTA | 1247: 0.01 / 0.07 / 0.91 | 2410: 0.22 / 0.57 / 1.73 | 333: 0.70 / 5.99 / 5.99 | 6: 0.37 / 0.72 / 0.72 | – |
| PRAXIS (dfs-scram) | 1557: 0.01 / 0.67 / 5.46 | 158: 4.92 / 5.49 / 5.99 | 2257: 5.99 / 5.99 / 5.99 | 24: 0.57 / 3.07 / 3.93 | – |
| Coyan (d4) | 1194: 0.03 / 0.07 / 1.14 | 2586: 0.01 / 0.02 / 4.05 | 84: 5.97 / 5.98 / 5.98 | – | – |

## 14. CPU-time check of the clocks

CPU time (user + system of the whole process tree) vs each tool's own clock. Baseline per tool = median CPU time on accepted trees < 30 BE; net CPU = CPU - baseline; ratio tool / V on trees both accept with both net CPU >= 10 ms. Wrong values are excluded by the adjudication (no hard-coded list).

| tool | trees < 30 BE | start-up baseline (median CPU) | 90th pct - median | median compute |
|---|---|---|---|---|
| VibeFTA | 33 | 1.42 ms | 0.31 ms | 0.142 ms |
| SCRAM | 33 | 35.10 ms | 1.66 ms | 0.135 ms |
| SCRAM-CPP | 33 | 34.91 ms | 1.53 ms | 0.292 ms |
| PRAXIS | 32 | 1.71 ms | 0.21 ms | 0.071 ms |
| Storm-dft | 32 | 39.78 ms | 2.72 ms | 0.607 ms |
| Coyan | 32 | 9.50 ms | 3.40 ms | 8.693 ms |
| XFTA | 32 | 6.19 ms | 3.49 ms | 0.000 ms |

Cells: compute-time ratio \| net-CPU ratio [95 % CI] (trees used of trees both solve).

| tool / V | all | < 300 | 300–999 | >= 1000 |
|---|---|---|---|---|
| SCRAM | 4.81 \| 6.68 [5.05, 9.08] (194 of 720) | 6.05 \| 6.80 [2.92, 15.53] (30 of 400) | 8.74 \| 10.65 [7.38, 15.41] (91 of 233) | 2.08 \| 3.71 [2.27, 6.15] (73 of 87) |
| SCRAM-CPP | 6.86 \| 9.51 [7.01, 13.02] (194 of 717) | 5.79 \| 7.22 [3.04, 17.45] (33 of 400) | 12.78 \| 16.65 [11.28, 24.12] (88 of 230) | 3.49 \| 5.49 [3.31, 9.03] (73 of 87) |
| PRAXIS | 40.22 \| 38.98 [25.91, 59.21] (66 of 513) | 12.58 \| 14.96 [5.37, 40.16] (9 of 367) | 106.90 \| 107.00 [59.81, 195.99] (22 of 100) | 29.34 \| 26.43 [15.86, 44.20] (35 of 46) |
| Storm-dft | 47.01 \| 59.68 [38.75, 92.48] (50 of 460) | 33.04 \| 40.68 [19.91, 69.43] (8 of 337) | 118.51 \| 131.93 [75.81, 228.62] (21 of 91) | 21.33 \| 31.24 [16.41, 63.57] (21 of 32) |
| Coyan | 20.67 \| 18.54 [10.50, 33.80] (53 of 452) | 20.75 \| 19.11 [5.10, 57.87] (7 of 328) | 43.04 \| 40.37 [6.60, 223.66] (6 of 73) | 18.51 \| 16.41 [8.44, 32.61] (40 of 51) |
| XFTA | – \| 67.14 [22.31, 181.61] (17 of 410) | – \| 5.48 [1.77, 16.61] (5 of 344) | 68.92 \| 78.53 [22.93, 237.79] (5 of 49) | 416.49 \| 359.69 [157.26, 780.47] (7 of 17) |

## 15. Part check: the 98 VibeFTA-only trees (1200 s, 32 GiB, 1 repetition)

| tool | solved | wrong | timeout | memory | error | n/a | not run | missing | pending |
|---|---|---|---|---|---|---|---|---|---|
| VibeFTA | 98 | 0 | 0 | 0 | 0 | 0 | 33 | 0 | 0 |
| SCRAM | 20 | 0 | 5 | 73 | 0 | 33 | 0 | 0 | 0 |
| PRAXIS (dfs-scram) | 2 | 0 | 5 | 91 | 0 | 33 | 0 | 0 | 0 |
| XFTA | 0 | 0 | 89 | 9 | 0 | 33 | 0 | 0 | 0 |
| Storm-dft | 3 | 0 | 28 | 63 | 0 | 37 | 0 | 0 | 0 |

- Of the 98 original trees, 23 got a value from at least one other tool; on 23 all such values agree with V within 1e-4.
- Trees by number of other families with a value: {1: 21, 2: 2}.
- V in part check: 98 solved, median compute 2.21 s, max 55.7 s.

## 16. Consistency with the final run (same configurations on the original trees)

- scram: solved now only ; solved then only `wang/ft69` (then 54.3 s, now timeout), `wang/ft407` (then 57.2 s, now memory)
- scram-cpp: solved now only ; solved then only `aralia-nc/das9701` (then 53.6 s, now timeout)
- praxis: solved now only ; solved then only `openpra-1to50k/ft-openpsa-20000Gates` (then 53.7 s, now timeout)
- coyan-d4: solved now only `ncsu/ft-openpsa-100-07` (60 s); solved then only 
- xfta: solved now only ; solved then only `wang/ft199` (then 54.7 s, now timeout)
Status = returned value (2 of 3; before the cross-check) now vs then; time ratio now / then on trees solved in both.

| configuration | trees compared | same status | solved now only | solved then only | max rel. prob. diff. | time now / then |
|---|---|---|---|---|---|---|
| VibeFTA (old V3-U) | 1122 | 1122 | 0 | 0 | 0.0e+00 | 0.712 [0.692, 0.731] (730) |
| SCRAM | 1122 | 1120 | 0 | 2 | 0.0e+00 | 1.02 [1, 1.03] (620) |
| SCRAM-CPP | 1122 | 1121 | 0 | 1 | 0.0e+00 | 1 [0.989, 1.01] (615) |
| PRAXIS | 1122 | 1121 | 0 | 1 | 0.0e+00 | 1 [0.987, 1.01] (465) |
| PRAXIS (dfs-scram) | 1122 | 1122 | 0 | 0 | 1.5e-15 | 1.02 [1.01, 1.03] (470) |
| Storm-dft | 1122 | 1122 | 0 | 0 | 0.0e+00 | 0.968 [0.952, 0.984] (422) |
| Coyan | 1122 | 1122 | 0 | 0 | 0.0e+00 | 0.971 [0.955, 0.986] (415) |
| Coyan (d4) | 1122 | 1121 | 1 | 0 | 0.0e+00 | 0.953 [0.929, 0.979] (375) |
| XFTA | 1122 | 1121 | 0 | 1 | 0.0e+00 | 1.11 [1.08, 1.14] (122) |

## 17. Machine, manifest and load (part main)

- Machine: server, AMD Ryzen 9 7950X 16-Core Processor, 32 logical CPUs, 187.9 GB RAM, kernel 5.15.0-139-generic, governor ondemand, boost on, Docker 28.1.1.
- Limits: 60.0 s, memory 6g, memory+swap 6g; slots: 1, 2, 3, 4, 9, 10, 11, 12.
- Run: start 2026-12-02T20:12:58+01:00, end 2026-12-06T06:35:17+01:00, units 4374, jobs 88008, invocations 1, status finished.
- Binary of V: /work/bench/bin/fta-340697b-x86, SHA-256 2acb1ee05c4cb969…
- Images: fta-bench-coyan 1b46996c465b, fta-bench-coyan-d4 51f726d88201, fta-bench-praxis edea9e5fb2d5, fta-bench-scram 2548736e96cf, fta-bench-scram-cpp 7f2ba73391de, fta-bench-storm-timed dc77c7867376, fta-bench-xfta 42fc613795f0, fta-dev-next 8a4244621bd7
- warm-up ft28 (8 runs): 3.51–3.79 s, median 3.66 s (calibration 3.64 s; median +0.5 %).
- filler ft28 (634 runs): 2.70–4.90 s, median 3.60 s (calibration 3.64 s; median -1.1 %).
- Load log: 9022 samples (2026-12-02 20:13:01 to 2026-12-06 06:34:45), load average 0.05–9.54 (median 8.21); samples with a foreign process: 5 (2026-12-03 02:51:20 root:100.0:unattended-upgr; 2026-12-04 06:53:44 root:31.5:unattended-upgr; 2026-12-04 08:26:11 root:100.0:unattended-upgr; 2026-12-05 06:53:24 root:100.0:unattended-upgr; 2026-12-06 06:03:15 root:100.0:unattended-upgr).
- pauses.tsv: 0 lines.
- infra.jsonl: 0 lines.
- Records not on their slot's CPU: 0.
- Drift V (trees solved in all 3 repetitions, >= 1 ms; GM of time / per-tree median): rep 1 1.008 (616), rep 2 1.007 (616), rep 3 1.011 (616).
- Drift scram (trees solved in all 3 repetitions, >= 1 ms; GM of time / per-tree median): rep 1 1.033 (424), rep 2 1.029 (424), rep 3 1.032 (424).

## 17. Machine, manifest and load (part check)

- Machine: server, AMD Ryzen 9 7950X 16-Core Processor, 32 logical CPUs, 187.9 GB RAM, kernel 5.15.0-139-generic, governor ondemand, boost on, Docker 28.1.1.
- Limits: 1200.0 s, memory 32g, memory+swap 32g; slots: 2, 3, 10, 11.
- Run: start 2026-12-06T06:35:18+01:00, end 2026-12-06T23:57:45+01:00, units 131, jobs 486, invocations 1, status finished.
- Binary of V: /work/bench/bin/fta-340697b-x86, SHA-256 2acb1ee05c4cb969…
- Images: fta-bench-praxis edea9e5fb2d5, fta-bench-scram 2548736e96cf, fta-bench-storm-timed dc77c7867376, fta-bench-xfta 42fc613795f0, fta-dev-next 8a4244621bd7
- warm-up ft28 (4 runs): 3.04–3.20 s, median 3.08 s (calibration 3.01 s; median +2.5 %).
- filler ft28 (1834 runs): 2.66–3.16 s, median 3.00 s (calibration 3.01 s; median -0.4 %).
- Load log: 1921 samples (2026-12-06 06:35:21 to 2026-12-06 23:57:25), load average 3.99–8.81 (median 4.09); samples with a foreign process: 0.
- pauses.tsv: 0 lines.
- infra.jsonl: 0 lines.
- Records not on their slot's CPU: 0.

Tables: bench/analysis/out/tables_rerun (15); figures: bench/analysis/out/figs_rerun (solved_vs_time_original, solved_vs_time_ccfx, solved_vs_time_fresh, ratio_by_size, fresh_vs_original, orders_solved_vs_time, bdd_sizes, time_breakdown).

Analysis time 8 s.
