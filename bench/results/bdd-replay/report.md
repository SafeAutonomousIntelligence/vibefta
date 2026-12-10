# BDD trace replay (level A) and pipeline overhead (level C), 2026-11-07/08

Method: docs/BDD_TRACES.md (trace format, drivers, configurations, comparison with
bdd-benchmark); level C: docs/ENGINES.md. Full tables incl. per tree: `tables-*.md`.

## Setup

- Workload: the trace dataset (not part of this release; it can be regenerated with
  `bench/bddreplay/record.py`): 80 trees with a trace of the order VibeFTA
  chooses (`auto`), 78 with the fixed `dfs` order (69 of the 84 trees of the BDD-engine comparison
  plus 11 larger trees of the Wang/OpenPRA sample; the 41 trees without a trace are listed in
  docs/BDD_TRACES.md). Recorded by the development version of VibeFTA of that date.
- Libraries: VibeFTA's own package (`bdd.hpp`), CUDD 3.0.0, BuDDy 2.4 (SSoelvsten fork 5aca063),
  Sylvan 1.9.4 (Lace 1.5.3, 1 worker), OxiDD 0.13.0 (native Rust, BCDD, 1 thread), Adiar 2.1.1.
  C/C++ drivers and libraries: clang-18 -O3; OxiDD: Rust 1.91.0 release, fat LTO. Image
  `vibefta-bddreplay`.
- Per run (one process): parse the trace (untimed), create the manager (init, timed separately),
  execute all operations (build: the compared number), probability by a memoised traversal
  (timed separately), verification of every output's node count and the top-event probability
  (relative 1e-12). One manager per tree, no reset between modules, no node limit, no reordering.
- One container pinned to core 5, 3 GB, one process at a time, 60 s timeout; 5 rounds per (tree,
  library, config) for `auto` (3 for `dfs`, 1 for the tuning grid), library order reversed in every
  second round; a run that timed out is not repeated. Times: median over rounds per tree.
- Noise: the host (Docker Desktop VM on macOS) ran another benchmark on cores 1-3 at the same
  time. On trees with >= 100 ms build time the median relative spread (max - min)/median over the
  5 rounds is 0.26-0.44 for own, CUDD, OxiDD, Sylvan and BuDDy-defaults, 0.63 for Adiar and 2.1 for
  BuDDy-equal (whose 2 GB preallocated table makes memory effects dominate, e.g. aralia/jbd9601:
  60, 3270, 186, 2082, 269 ms). Differences below about 30 % on a single tree are not meaningful;
  per-tree medians, ratios with bootstrap intervals and sums over many trees are more robust.

## Verification

No wrong result: every completed replay reproduced every output's node count (complement-edge
counts for own, CUDD, Sylvan, OxiDD; plain counts for BuDDy and Adiar) and the probability
(maximum relative difference 0 for every library: the traversal uses the arithmetic of
VibeFTA's evaluate()).

## Level A, order chosen by VibeFTA (`auto`, 80 trees, 5 rounds)

Groups without Adiar (2-3 orders of magnitude slower here; including it shrinks the common tree
set, see `tables-auto.md`). Sums over the trees solved by every library of the group; small = best
median build < 10 ms; ratio = build(lib) / build(fastest of the group) per tree, geometric mean
with 95 % bootstrap interval over trees; trees won = fastest within 1 %.

Library defaults (74 trees solved by all five: 49 small, 25 substantial)

| library | solved / timeout | init median | build sum (74) | small | substantial | ratio geo-mean [95 % CI] | median ratio | ratio substantial [95 % CI] | trees won (substantial) | peak RSS max |
|---|---|---|---|---|---|---|---|---|---|---|
| CUDD | 80 / 0 | 0.70 ms | 16.85 s | 57 ms | 16.79 s | 1.04 [1.02, 1.06] | 1.00 | 1.13 [1.08, 1.18] | 58 (10) | 441 MB |
| OxiDD | 80 / 0 | 2.38 ms | 16.56 s | 126 ms | 16.43 s | 2.77 [2.35, 3.32] | 2.50 | 1.47 [1.29, 1.67] | 8 (8) | 634 MB |
| own | 80 / 0 | 0.47 ms | 19.33 s | 85 ms | 19.24 s | 1.73 [1.64, 1.84] | 1.74 | 1.81 [1.61, 2.03] | 0 (0) | 628 MB |
| Sylvan | 80 / 0 | 4.00 ms | 26.79 s | 1.19 s | 25.60 s | 25.1 [16.4, 39.4] | 16.0 | 2.85 [2.39, 3.51] | 0 (0) | 912 MB |
| BuDDy | 74 / 6 | 4.24 ms | 88.78 s | 73 ms | 88.71 s | 1.85 [1.48, 2.41] | 1.41 | 2.93 [1.59, 5.90] | 9 (8) | 103 MB |
| Adiar | 71 / 9 | 0.49 ms | see below | | | | | | | 412 MB |

Equal memory, 2048 MiB (80 trees solved by all five: 47 small, 33 substantial)

| library | solved / timeout | init median | build sum (80) | small | substantial | ratio geo-mean [95 % CI] | median ratio | ratio substantial [95 % CI] | trees won (substantial) | peak RSS max |
|---|---|---|---|---|---|---|---|---|---|---|
| CUDD | 80 / 0 | 1.85 ms | 23.05 s | 39 ms | 23.01 s | 1.04 [1.02, 1.06] | 1.00 | 1.09 [1.04, 1.15] | 68 (21) | 1151 MB |
| OxiDD | 80 / 0 | 2.65 ms | 22.25 s | 93 ms | 22.16 s | 2.51 [2.10, 3.01] | 2.09 | 1.26 [1.17, 1.37] | 12 (12) | 632 MB |
| own | 80 / 0 | 0.51 ms | 31.35 s | 58 ms | 31.29 s | 1.68 [1.59, 1.77] | 1.72 | 1.72 [1.57, 1.90] | 1 (1) | 628 MB |
| Sylvan | 80 / 0 | 4.07 ms | 36.97 s | 93 ms | 36.87 s | 3.23 [2.69, 3.93] | 2.58 | 1.97 [1.82, 2.17] | 0 (0) | 592 MB |
| BuDDy | 80 / 0 | 741 ms | 45.42 s | 1.45 s | 43.97 s | 10.5 [7.9, 14.1] | 8.19 | 4.96 [3.49, 7.28] | 0 (0) | 1994 MB |
| Adiar | 71 / 9 | 0.48 ms | see below | | | | | | | 410 MB |

Init time (not in the build sums), summed over the 74 trees solved by all but Adiar: own 39 / 43
ms (defaults / equal), CUDD 75 / 195 ms, OxiDD 245 / 294 ms, Sylvan 296 / 300 ms, BuDDy 322 ms /
53.4 s (equal: the 2 GB table is initialised up front), Adiar 39 / 35 ms. Probability traversal
(separate): 0.33-0.97 s in total for the node-table libraries, 2.8 s for Adiar. Peak node counts:
own max 3.47M, CUDD max 4.58M (defaults) / 14.8M (equal, incl. dead nodes); BuDDy, Sylvan and
OxiDD report table sizes or end counts only, Adiar none.

Adiar solved 71 of 80 trees in both configurations (9 timeouts); on these 71 trees its build sum
is 239 s (defaults) / 245 s (equal) against 4.4-15 s for the other libraries on the same trees;
geo-mean ratio to the fastest per tree 515 / 349, on substantial trees 42 / 27. Each Adiar
operation produces a new file-backed BDD; for fault-tree gates with small intermediate BDDs the
per-operation cost dominates.

Cactus plot: `cactus-auto.png` (and `cactus-dfs.png`).

## Robustness: fixed `dfs` order (equal memory, 78 trees, 3 rounds)

| library | solved / timeout | build sum (77 common) | ratio geo-mean [95 % CI] | ratio substantial [95 % CI] | trees won (substantial) |
|---|---|---|---|---|---|
| CUDD | 77 / 1 | 14.82 s | 1.03 [1.01, 1.06] | 1.09 [1.03, 1.19] | 68 (16) |
| OxiDD | 77 / 1 | 12.26 s | 2.71 [2.24, 3.37] | 1.20 [1.09, 1.33] | 10 (10) |
| own | 78 / 0 | 28.95 s | 1.78 [1.61, 2.04] | 1.93 [1.50, 2.74] | 2 (2) |
| Sylvan | 77 / 1 | 26.62 s | 3.34 [2.79, 4.13] | 2.10 [1.87, 2.38] | 0 (0) |
| BuDDy | 77 / 1 | 22.41 s | 5.85 [4.64, 7.47] | 2.74 [2.09, 3.55] | 0 (0) |
| Adiar | 73 / 5 | - | - | - | 0 |

The tree the others do not finish within 60 s with `dfs` is aralia-nc/das9701 (own solves it).
The ranking agrees with the `auto` order.

## Tuned configurations (grid on 27 training trees, evaluated on the 53 others)

Grid and choice: `tuning-grid.md`. Chosen: own `and_div=1 ite_div=8` (AND cache as large as the
unique table), CUDD `unique=4096 cache=2^20`, BuDDy `nodes=2^23 ratio=4` (plain doubling), Sylvan
`ratio=1 initial=4`, OxiDD `cache_ratio=64` (= its equal-memory setting). Within a library's grid
the differences were mostly within the noise (CUDD 4.39-5.02 s, own 7.72-8.76 s, OxiDD 4.60-5.85 s
on the training trees); failing points: BuDDy with an initial table of 2^20 nodes (4 timeouts),
own `and_div=4` and Sylvan `ratio=2 initial=10` (1 timeout each). Adiar has no table or cache to
tune.

Evaluation trees (53; every library solves all in equal and tuned; BuDDy-defaults 50):

| library | build sum defaults | equal | tuned | tuned: ratio geo-mean [95 % CI] | tuned: ratio substantial [95 % CI] | trees won, tuned group (substantial) |
|---|---|---|---|---|---|---|
| BuDDy | 38.44 s (50 trees) | 29.40 s | 12.59 s | 1.49 [1.39, 1.60] | 1.17 [1.11, 1.25] | 7 (7) |
| OxiDD | 13.80 s | 16.82 s | 15.51 s | 1.86 [1.61, 2.22] | 1.37 [1.25, 1.51] | 0 (0) |
| CUDD | 14.79 s | 16.93 s | 16.49 s | 1.14 [1.09, 1.19] | 1.08 [1.02, 1.16] | 26 (14) |
| own | 15.36 s | 21.07 s | 19.41 s | 1.31 [1.21, 1.43] | 1.79 [1.59, 2.01] | 20 (0) |
| Sylvan | 21.94 s | 24.75 s | 22.00 s | 8.20 [5.73, 11.9] | 2.12 [1.93, 2.32] | 0 (0) |

(defaults sums over the 50 evaluation trees solved by all in that configuration.) Tuned, BuDDy has
the smallest sum on the evaluation trees and CUDD the smallest per-tree ratio; the own package with
the larger AND cache is fastest on 20 small trees but 1.79x the best on substantial ones.

## Level A summary

By the per-tree ratio to the fastest library and by trees won, CUDD is the fastest library in all
three configurations and both orders (geo-mean ratio 1.03-1.04 in defaults/equal, 1.14 tuned). On
sums over substantial trees OxiDD is equal to or slightly below CUDD (defaults 16.4 vs 16.8 s, equal 22.2 vs 23.0 s) and below it
(dfs); tuned BuDDy has the smallest sum on the evaluation trees. The own package is 1.65-1.78x the
fastest per tree (geo-mean) and 1.7-1.9x on substantial trees; with a tuned AND cache 1.31x overall.

## Level C: whole pipeline (`vibefta analyze --bdd-engine`, 80 trees, 3 rounds)

analysis = analyze() without parsing; BDD build = timingMs.bdd (all module builds incl. the
heuristic race and the freeze). 79 trees solved by every engine (Sylvan: one timeout, aralia-nc/cea9601).

| engine | analysis sum | BDD build sum | race (discarded attempts) | freeze | geo-mean ratio analysis to own | geo-mean ratio BDD to own |
|---|---|---|---|---|---|---|
| own | 67.35 s | 46.59 s | - | 1.95 s | 1.00 | 1.00 |
| own-iface | 78.05 s | 57.51 s | 19.47 s | 14.07 s | 1.08 | 1.09 |
| cudd | 99.97 s | 79.21 s | 10.09 s | 12.67 s | 1.87 | 2.32 |
| cudd-direct | 82.73 s | 61.22 s | 27.67 s (whole race, on own) | 12.65 s | 1.52 | 1.92 |
| oxidd | 118.68 s | 64.80 s | 12.13 s | 13.26 s | 2.62 | 2.26 |
| buddy | 131.52 s | 107.78 s | 24.85 s | 13.30 s | 3.32 | 4.21 |
| sylvan | 173.17 s | 128.49 s | 37.29 s | 15.97 s | 3.46 | 4.35 |

Split of the time (build `engines-timing`: clock around every BddEngine call; same 79 trees, sums
of per-tree medians):

| engine | analysis | BDD build | library calls, final builds | of all calls: manager create/reset | race | freeze | adapter + build_module rest | preprocessing retries | other |
|---|---|---|---|---|---|---|---|---|---|
| own-iface | 80.95 s | 57.07 s | 24.16 s | 3.11 s | 18.85 s | 13.88 s | 0.18 s | 2.48 s | 21.39 s |
| cudd | 98.96 s | 78.98 s | 55.25 s | 33.71 s | 10.32 s | 13.00 s | 0.42 s | 2.56 s | 17.42 s |
| oxidd | 121.09 s | 67.59 s | 40.26 s | 28.30 s | 13.34 s | 13.60 s | 0.38 s | 5.76 s | 47.74 s |
| buddy | 130.01 s | 108.11 s | 69.29 s | 47.18 s | 24.59 s | 13.80 s | 0.42 s | 3.17 s | 18.73 s |
| sylvan | 178.99 s | 131.33 s | 76.82 s | 41.77 s | 37.77 s | 15.63 s | 1.11 s | 8.00 s | 39.66 s |

library calls (final builds) = engineCalls - raceCalls - retryCalls (incl. manager create/reset);
race = discarded race attempts incl. their library calls; adapter rest = BDD build - library -
race - freeze; retries = failed preprocessing attempts (outside BDD build); other = analysis -
BDD build - retries (instance, preprocessing, evaluation, and the destruction of the engine after
the build, which explains the larger values of OxiDD and Sylvan). The per-call clock is included
in the library share (two clock reads per call).

Reading: in the --bdd-engine pipeline the external libraries pay for a fresh manager per module
and per race attempt (CUDD: 33.7 s of its 55.3 s library time; the level-A replay uses one manager:
16.9-23.1 s for the same final-build operations on 74-80 trees), the race runs on every engine,
and freeze_engine costs about 13 s for every engine behind the interface (own: 2.0 s with its
direct freeze). own vs own-iface: 46.6 vs 57.5 s BDD build; most of the difference is the freeze
(14.1 vs 2.0 s); the virtual calls themselves are small.

Direct integration of the level-A winner (`--bdd-engine cudd-direct`; research option, not the
default): CUDD called directly (no interface), one manager without resets, the heuristic race once on
the own package, the final builds on CUDD. BDD build 61.2 s (cudd: 79.2 s, own: 46.6 s): race on
own 27.7 s (its builds are discarded, also for modules the race already completed), freeze 12.7 s,
final builds on CUDD about 21 s. Not done: keeping the own race result where the race completed
the module (CUDD only for modules beyond 1M nodes) and a direct CUDD-to-circuit freeze or a direct
probability traversal; both would remove most of the remaining difference.

## Remaining unfairness and limits

- The traces are VibeFTA's operation sequences: AND/OR as left folds sorted by level, ATLEAST by
  VibeFTA's ITE scheme, eager release. A library-specific encoding (n-ary operations, CUDD's
  threshold functions) is outside level A by design.
- One manager per tree for all modules (no reset) differs from VibeFTA's pipeline (reset per
  module); libraries whose cost grows with dead or unrelated nodes are affected differently.
- Sylvan's multi-worker mode was not measured (one measurement core).
- Defaults are partly a choice where a library has none: OxiDD needs a node capacity (the
  equal-memory sizing is used), BuDDy's defaults follow its manual (1M nodes, cache 10 000, growth
  by at most 50 000 nodes), Sylvan's follow its examples.
- Equal memory: BuDDy and OxiDD preallocate the 2048 MiB (BuDDy initialises it: 53 s of init time
  over 74 trees, excluded from the build sums), CUDD and the own package grow into it, Adiar
  manages it itself.
- Noise of the shared host (see Setup).
- No cross-check against a bdd-benchmark problem.
- The 26 large sample trees without a trace (beyond VibeFTA's 50M-node budget) are missing, so the
  substantial trees are mostly Aralia, SCRAM and Coyan trees up to about 10 s build time.

## Files

auto.jsonl, dfs.jsonl, tuning-grid.jsonl, tuned.jsonl (replay runs; one JSON line per run),
pipeline.jsonl, pipeline-timing.jsonl (level C), tables-auto.md, tables-auto-without-adiar.md,
tables-dfs.md, tables-tuned.md, tables-pipeline.md, tuning-grid.md, cactus-auto.png,
cactus-dfs.png. Reproduce: bench/bddreplay/run_all.sh.
