# BDD package optimisation, 2026-11-17

Own BDD package (`core/src/bdd.cpp`) before/after, against CUDD 3.0.0, on the level-A trace replay
(docs/BDD_TRACES.md) and on the whole VibeFTA pipeline; plus the number formatting of the readers.

## Setup

- Machine: Docker Desktop VM on macOS (Apple silicon), one container at a time pinned to core 8,
  3 GB; another benchmark ran on cores 1-3 at the same time (noise as in bench/results/bdd-replay).
- Development / test split: package parameters were only chosen on the development traces
  (`bench/bddreplay/dev.tsv`: Aralia, SCRAM, Coyan, FFORT and Wang trees, 71 traces); the OpenPRA traces
  (`bench/bddreplay/test.tsv`, 9; NCSU has no trace) and the NCSU/OpenPRA pipeline runs were measured
  once, at the end. One OpenPRA trace (BE_750_1_CCF) was in an initial profiling look (operation
  counts, before the split was agreed); no parameter was chosen on it.
- Binaries: `base` = the package before this optimisation; `new` = the package after it (the one in
  VibeFTA 1.0); CUDD 3.0.0 (image vibefta-bddreplay). Pipeline: `fta-base` = release build of VibeFTA
  without this optimisation, `fta-new` = with it, `fta-snapshot` = the VibeFTA binary of an earlier
  benchmark run (`bench/results/final-srv/`).
- Replay: `measure.py`, 3 rounds, library order reversed every second round; per tree the median;
  tables by `bench/bddreplay/compare.py` (small = best < 10 ms).
- Pipeline: `bench/bddreplay/ab_pipeline.py` (`vibefta analyze <file> --mission 1`, compute =
  `timingMs.analysis`), 3 rounds, binary order alternating; `ab_summary.py`.

## What changed (core/src/bdd.cpp, bdd.hpp)

1. AND and ITE loops: a subproblem is solved inline when it is terminal or a cache hit; a frame
   (32 bytes for AND) is pushed only for a real recursion step, and the cache slot is hashed once
   per step (before: a 40-byte frame pushed and popped for every subproblem, terminal ones
   included, a `switch` per stage, the slot hashed again for the insertion); ITE uses a member stack
   instead of a vector allocated per call.
2. CUDD's computed-cache rule for AND: no lookup or insertion when both operands are referenced at
   most once (`Node::aux` = parent edges, incremented when a node is created, recounted with the
   roots by every GC; it already held exact counts during sifting). This is what CUDD's
   `cuddBddAndRecur` does (`F->ref != 1 || G->ref != 1`).
3. `mk` inserts a new node into the empty slot its probe already found.

The rule changes only what is cached; the node allocation sequence, GC points, live-node counts
(budget, heuristic race) and results are unchanged.

## Why the package lost against CUDD (evidence)

perf on the baseline (wang/ft69, aralia-nc/das9701, coyan_random_31): 80-85 % of the time in `And`
and `mk`, dominated by cache misses on node loads (`level`/cofactors), the computed-cache line and
the unique-table probe. Operation counts on coyan_random_31: the baseline made 18.4M AND steps with
a cache lookup each (8.87M hits) and 9.6M insertions; CUDD made 10.5M lookups with 8.88M hits — the
same hits, i.e. the same recursion, but about 8M lookups and insertions fewer (operand pairs
referenced once), and per step its recursion did not touch a frame for terminal cases. The
baseline also lost cache entries to such pairs: on wang/ft69 the steps fell from 15.6M to 10.5M
with the rule. Per step the baseline took 83 ns vs about 51 ns for CUDD on that tree.

## Level A replay, development traces (71 trees, 27 substantial)

| config | run | build sum | small trees | substantial | ratio to fastest, geo-mean [95 % CI] | substantial [CI] | trees won (substantial) |
|---|---|---|---|---|---|---|---|
| defaults | own base | 16.16 s | 0.078 s | 16.09 s | 1.72 [1.66, 1.79] | 1.69 [1.58, 1.81] | 0 (0) |
| defaults | own new | 10.50 s | 0.058 s | 10.44 s | 1.13 [1.09, 1.17] | 1.09 [1.05, 1.13] | 25 (11) |
| defaults | CUDD | 13.87 s | 0.048 s | 13.82 s | 1.04 [1.02, 1.07] | 1.10 [1.04, 1.17] | 48 (16) |
| equal 2 GB | own base | 16.19 s | 0.078 s | 16.11 s | 1.72 [1.66, 1.78] | 1.69 [1.58, 1.81] | 0 (0) |
| equal 2 GB | own new | 10.60 s | 0.058 s | 10.54 s | 1.13 [1.09, 1.17] | 1.09 [1.05, 1.13] | 23 (11) |
| equal 2 GB | CUDD | 12.34 s | 0.049 s | 12.30 s | 1.04 [1.02, 1.06] | 1.08 [1.04, 1.14] | 51 (17) |

new / base on the substantial trees: 0.642 [0.602, 0.684] (defaults), 0.645 [0.605, 0.686] (equal).
Every replay verified (node counts and probability), also all 80 `auto` and 78 `dfs` traces.

Ablation on the development traces (2 rounds each, noisier; `ablation-*.jsonl`, ratio to the
version then current on substantial trees): without the cache rule 1.13 [1.07, 1.20]; keeping
cache entries of surviving nodes across GC (CUDD) 0.99 [0.94, 1.04] → not kept; AND cache as
large as the unique table (`and_div=1`) 1.03 [0.99, 1.07] → default unchanged; unique table grown
at 50 % instead of 70 % load 0.97 [0.92, 1.01] → not adopted (more memory, within noise);
prefetching the second cofactor pair's nodes 1.01 [0.98, 1.04] → not adopted.

## Whole pipeline, core corpus (development; 294 instances solved by all, 3 rounds)

| binary | compute sum | median | BDD build sum (`timingMs.bdd`) | ratio to fta-base, instances >= 20 ms (68) |
|---|---|---|---|---|
| fta-snapshot | 52.71 s | 1.18 ms | – | 1.001 [0.998, 1.005] |
| fta-base | 52.58 s | 1.37 ms | 35.27 s | 1 |
| fta-new | 43.79 s | 1.30 ms | 27.09 s | 0.765 [0.749, 0.781] |

Reports of fta-new and fta-base identical except timing on 294 of 294 (probabilities, stats incl.
peak and circuit nodes, chosen orders); fta-snapshot gives the same probabilities. The 14 core
instances not solved (1 round, 60 s): unchanged; aralia/nus9601, random_scram_21, 22 stop at the
node budget after 35.8 / 48.6 / 54.5 s (base) and 26.1 / 32.1 / 38.9 s (new); random_scram_23
times out at 60 s (base) and stops at the node budget after 57.1 s (new); 10 time out with both.

## Test set (OpenPRA traces, NCSU/OpenPRA pipeline; measured once at the end)

Replay, 9 OpenPRA traces (3 rounds; only one substantial tree, BE_750_1_CCF, the rest < 20 ms):

| config | run | build sum | ratio to fastest, geo-mean [95 % CI] | trees won | BE_750_1_CCF |
|---|---|---|---|---|---|
| defaults | own base | 2.60 s | 1.24 [1.16, 1.37] | 0 | 2576 ms |
| defaults | own new | 1.54 s | 1.04 [1.02, 1.07] | 2 | 1527 ms |
| defaults | CUDD | 1.62 s | 1.01 [1.00, 1.02] | 8 | 1601 ms |
| equal 2 GB | own base | 2.49 s | 1.27 [1.17, 1.42] | 0 | 2471 ms |
| equal 2 GB | own new | 1.51 s | 1.09 [1.05, 1.13] | 0 | 1490 ms |
| equal 2 GB | CUDD | 1.34 s | 1.00 [1.00, 1.00] | 9 | 1323 ms |

All replays verified.

Pipeline, the NCSU and OpenPRA instances fta-snapshot solved in an earlier benchmark run (66
OpenPRA + 109 NCSU; 3 rounds, 60 s, 3 GB):

| set | binary | instances | compute sum | median |
|---|---|---|---|---|
| OpenPRA | fta-base | 66 | 47.89 s | 5.14 ms |
| OpenPRA | fta-new | 66 | 30.54 s | 4.89 ms |
| NCSU | fta-base | 108 | 173.94 s | 194.2 ms |
| NCSU | fta-new | 108 | 111.62 s | 138.7 ms |

Ratio fta-new / fta-base on the 116 instances >= 20 ms: 0.750 [0.704, 0.792]. Reports identical
except timing on 174 of 174. ncsu/ccf8-ft-openpsa-800-05 was killed by the 3 GB container limit
with both binaries in every round (final-ncsu ran with 6 GB). The instances unsolved in final-*
were not rerun (most time out at 60 s).

## Number formatting (`io::fmt_number`, core/src/io_common.cpp)

`std::to_chars` (shortest round-trip, scientific) replaces the search over `%.*e` precisions
1..17 with `strtod`; the plain-decimal form uses `to_chars` with the same number of decimals as
before. Output: 40.2M doubles (random bit patterns, uniform and log-uniform probabilities, short
decimals and their neighbours, boundaries) give byte-identical text; `vibefta convert` to JSON and
XML of every file of tests/oracle/load_corpora.py (2722 conversions; 540 fail identically in both)
gives identical bytes. 200 000 probabilities with 17 digits: 748 ms → 25 ms.

Load (`vibefta info`, wall incl. process start, median of 5):

| model | XML before → after | JSON copy before → after |
|---|---|---|
| p100k-01 (100k BE) | 569 → 219 ms | 514 → 178 ms |
| p100k-09 | 684 → 304 ms | 596 → 238 ms |
| g50k (all p = 0.05) | 197 → 177 ms | 164 → 143 ms |
| voter100k (UTF-16) | 665 → 298 ms | 512 → 176 ms |

## Files

replay-dev.jsonl, replay-test.jsonl (measure.py), ablation-1.jsonl, ablation-2.jsonl,
pipeline-core.jsonl, pipeline-core-unsolved.jsonl, pipeline-test.jsonl (ab_pipeline.py).
