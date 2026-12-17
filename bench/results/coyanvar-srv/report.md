# Coyan variants: bench/results/coyanvar-srv/main
records 9149 of 11592 expected jobs; 1288 trees; duplicates 0
adaptive-skipped jobs (failed in reps 1 and 2, rep 3 cannot change the outcome): 2443
discarded tree-repetitions (foreign load or stall): 0
infrastructure failures (infra.jsonl): 0

## Outcomes (paper definition: solved = >= 2 of 3 repetitions and value accepted)

| configuration | set | trees | solved | wrong | timeout | memory | error | pending | missing | n/a |
|---|---|---|---|---|---|---|---|---|---|---|
| Coyan (GPMC, default) | original | 1002 | 414 | 0 | 576 | 12 | 0 | 0 | 0 | 0 |
| Coyan (GPMC, default) | ccfx | 94 | 13 | 0 | 81 | 0 | 0 | 0 | 0 | 0 |
| Coyan (GPMC, default) | fresh | 192 | 24 | 0 | 162 | 6 | 0 | 0 | 0 | 0 |
| Coyan (GPMC, default) | all | 1288 | 451 | 0 | 819 | 18 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | original | 1002 | 509 | 6 | 472 | 15 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | ccfx | 94 | 13 | 0 | 81 | 0 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | fresh | 192 | 31 | 0 | 155 | 6 | 0 | 0 | 0 | 0 |
| Coyan -n (GPMC) | all | 1288 | 553 | 6 | 708 | 21 | 0 | 0 | 0 | 0 |
| Coyan (SharpSAT-TD) | original | 1002 | 385 | 0 | 567 | 11 | 39 | 0 | 0 | 0 |
| Coyan (SharpSAT-TD) | ccfx | 94 | 2 | 0 | 92 | 0 | 0 | 0 | 0 | 0 |
| Coyan (SharpSAT-TD) | fresh | 192 | 22 | 0 | 149 | 5 | 16 | 0 | 0 | 0 |
| Coyan (SharpSAT-TD) | all | 1288 | 409 | 0 | 808 | 16 | 55 | 0 | 0 | 0 |

Paper (rerun, same rule): Coyan 415, Coyan (d4) 376 solved original trees; this run's default Coyan: 414.
default Coyan, this run vs rerun: same solved/unsolved verdict on 1287 of 1288 trees; solved only now 0, only then 1

## Values

| configuration | returned (>= 2 reps) | vs reference: within 1e-4 / disagree / underflow / no ref | vs VibeFTA: compared | > 1e-9 | > 1e-4 | max rel. diff | max rel. diff between repetitions |
|---|---|---|---|---|---|---|---|
| Coyan (GPMC, default) | 451 | 445 / 0 / 0 / 6 | 451 | 0 | 0 | 3.3e-11 | 0.0e+00 |
| Coyan -n (GPMC) | 559 | 542 / 6 / 0 / 11 | 558 | 16 | 6 | 2.7e-01 | 0.0e+00 |
| Coyan (SharpSAT-TD) | 409 | 408 / 0 / 0 / 1 | 409 | 0 | 0 | 3.3e-11 | 1.0e-15 |

Coyan -n (GPMC), largest differences to VibeFTA:
  coyan_gen/coyan_random_27                          9.9920072216264089e-16 vs V 1.3607242704291237e-15 (rel 2.7e-01) [not accepted: disagree]
  coyan_gen/coyan_random_23                          2.9976021664879227e-15 vs V 2.3550451360991502e-15 (rel 2.1e-01) [not accepted: disagree]
  coyan_gen/coyan_random_29                          4.9960036108132044e-15 vs V 4.5401075850673995e-15 (rel 9.1e-02) [not accepted: disagree]
  coyan_gen/coyan_random_26                          4.8960835385969403e-14 vs V 4.9416824823753381e-14 (rel 9.2e-03) [not accepted: disagree]
  coyan_gen/coyan_random_31                          5.9596771961878403e-13 vs V 5.9751889573460342e-13 (rel 2.6e-03) [not accepted: disagree]

## Compute time (Coyan's own clock; median over trees)

| configuration | solved: median | solved by all 3 configurations (394 trees): median | geometric mean of ratio to default |
|---|---|---|---|
| Coyan (GPMC, default) | 36.9 ms | 32.4 ms | 1.00 |
| Coyan -n (GPMC) | 40.8 ms | 23.2 ms | 0.74 |
| Coyan (SharpSAT-TD) | 2.03 s | 2.03 s | 42.68 |

## Gains and losses against the default (same queue)

| configuration | set | solved, default not | default solved, this not | both | neither |
|---|---|---|---|---|---|
| Coyan -n (GPMC) | original | 101 | 6 | 408 | 487 |
| Coyan -n (GPMC) | ccfx | 0 | 0 | 13 | 81 |
| Coyan -n (GPMC) | fresh | 7 | 0 | 24 | 161 |
| Coyan -n (GPMC) | all | 108 | 6 | 445 | 729 |
  Coyan -n (GPMC): trees lost by outcome: {'wrong': 6}
| Coyan (SharpSAT-TD) | original | 9 | 38 | 376 | 579 |
| Coyan (SharpSAT-TD) | ccfx | 0 | 11 | 2 | 81 |
| Coyan (SharpSAT-TD) | fresh | 0 | 2 | 22 | 168 |
| Coyan (SharpSAT-TD) | all | 9 | 51 | 400 | 828 |
  Coyan (SharpSAT-TD): trees lost by outcome: {'timeout': 51}

Note: -n changes the CNF only when the top gate (after Coyan's simplification) is an OR; elsewhere coyan-n runs the same computation as the default.

wrote bench/results/coyanvar-srv/summary.json
