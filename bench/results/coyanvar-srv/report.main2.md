# Coyan variants: bench/results/coyanvar-srv/main2
records 6162 of 7728 expected jobs; 1288 trees; duplicates 0
adaptive-skipped jobs (failed in reps 1 and 2, rep 3 cannot change the outcome): 1566
discarded tree-repetitions (foreign load or stall): 0
infrastructure failures (infra.jsonl): 0

## Outcomes (paper definition: solved = >= 2 of 3 repetitions and value accepted)

| configuration | set | trees | solved | wrong | timeout | memory | error | pending | missing | n/a |
|---|---|---|---|---|---|---|---|---|---|---|
| Coyan (GPMC, default) | original | 1002 | 414 | 0 | 570 | 18 | 0 | 0 | 0 | 0 |
| Coyan (GPMC, default) | ccfx | 94 | 13 | 0 | 81 | 0 | 0 | 0 | 0 | 0 |
| Coyan (GPMC, default) | fresh | 192 | 24 | 0 | 161 | 7 | 0 | 0 | 0 | 0 |
| Coyan (GPMC, default) | all | 1288 | 451 | 0 | 812 | 25 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | original | 1002 | 509 | 6 | 469 | 18 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | ccfx | 94 | 13 | 0 | 81 | 0 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | fresh | 192 | 31 | 0 | 154 | 7 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | all | 1288 | 553 | 6 | 704 | 25 | 0 | 0 | 0 | 0 |

Paper (rerun, same rule): Coyan 415, Coyan (d4) 376 solved original trees; this run's default Coyan: 414.
default Coyan, this run vs rerun: same solved/unsolved verdict on 1287 of 1288 trees; solved only now 0, only then 1

## Values

| configuration | returned (>= 2 reps) | vs reference: within 1e-4 / disagree / underflow / no ref | vs VibeFTA: compared | > 1e-9 | > 1e-4 | max rel. diff | max rel. diff between repetitions |
|---|---|---|---|---|---|---|---|
| Coyan (GPMC, default) | 451 | 445 / 0 / 0 / 6 | 451 | 0 | 0 | 3.3e-11 | 1.3e-15 |
| Coyan -n (GPMC) | 559 | 542 / 6 / 0 / 11 | 558 | 16 | 6 | 2.7e-01 | 0.0e+00 |

Coyan -n (GPMC), largest differences to VibeFTA:
  coyan_gen/coyan_random_27                          9.9920072216264089e-16 vs V 1.3607242704291237e-15 (rel 2.7e-01) [not accepted: disagree]
  coyan_gen/coyan_random_23                          2.9976021664879227e-15 vs V 2.3550451360991502e-15 (rel 2.1e-01) [not accepted: disagree]
  coyan_gen/coyan_random_29                          4.9960036108132044e-15 vs V 4.5401075850673995e-15 (rel 9.1e-02) [not accepted: disagree]
  coyan_gen/coyan_random_26                          4.8960835385969403e-14 vs V 4.9416824823753381e-14 (rel 9.2e-03) [not accepted: disagree]
  coyan_gen/coyan_random_31                          5.9596771961878403e-13 vs V 5.9751889573460342e-13 (rel 2.6e-03) [not accepted: disagree]

## Compute time (Coyan's own clock; median over trees)

| configuration | solved: median | solved by all 2 configurations (445 trees): median | geometric mean of ratio to default |
|---|---|---|---|
| Coyan (GPMC, default) | 44.9 ms | 44.7 ms | 1.00 |
| Coyan -n (GPMC) | 49.0 ms | 40.8 ms | 0.70 |

## Gains and losses against the default (same queue)

| configuration | set | solved, default not | default solved, this not | both | neither |
|---|---|---|---|---|---|
| Coyan -n (GPMC) | original | 101 | 6 | 408 | 487 |
| Coyan -n (GPMC) | ccfx | 0 | 0 | 13 | 81 |
| Coyan -n (GPMC) | fresh | 7 | 0 | 24 | 161 |
| Coyan -n (GPMC) | all | 108 | 6 | 445 | 729 |
  Coyan -n (GPMC): trees lost by outcome: {'wrong': 6}

Note: -n changes the CNF only when the top gate (after Coyan's simplification) is an OR; elsewhere coyan-n runs the same computation as the default.

wrote bench/results/coyanvar-srv/summary.main2.json
