# Variable-order study: held-out module dataset (unused Wang trees)

Track B, step B5c. The same kind of data as the development dataset of `bench/orderstudy` (commit c19edab:
module dumps, distinct modules, features, sizes of the ten heuristic orders, sifting, exact optimum for small
modules), built from Wang trees that no earlier step used. It is meant for **one** evaluation of rules that were
frozen on the development data. Nothing was analysed on it while building it: `counts.py` reports counts only
(trees, modules, overlap, n >= 4, NT, no size), no ratio, ranking or per-heuristic result.

## Tree list (`trees.tsv`, `mk_trees.py`)

All 1009 Wang trees (`ft<N>.xml` in `benchmarks/external/wang-fault-tree-statistic/converted/openpsa`) minus
- wang200 (`bench/results/p2-runs/full-wang200.tsv`, identical to `bench/orderstudy/trees/full-wang200.tsv` of the
  development dataset; 200 trees),
- the Wang trees of the Phase 2 development sample (`bench/samples/phase2-dev.tsv`; 34, all inside wang200),
- the Phase 2F held-out sample (`bench/samples/phase2f-wang-heldout.tsv`; 200, drawn by
  `bench/p2/mk_wang_heldout.py` from the trees outside the first two).

= 609 trees.

## Pipeline

As `bench/orderstudy/README.md`, with these differences:
- VibeFTA of main 1d3f9e5 (Phase 2A-2F, default settings = race p0) with the hook `FTA_DUMP_STUDY` ported
  (below). The development dataset was dumped with 1c3ff1d (Phase 2A); main's preprocessing changed since
  (2C/2D), so modules of the same tree can differ, which is why the key overlap with development is small.
- 30 s per tree (development: 60 s), 3 GB per container. The dump started on cores 8 and 9 (167 trees), then
  continued on six cores (8, 9, 1, 2, 3, 4; the old containers were stopped right after a finished tree, so
  no finished tree was lost). A first 6-core restart dealt the remaining trees by a list computed at each
  container's start, so two shards shared trees; all 41 records of that restart and their dumps were dropped
  and redone with the fixed deal (`rows[k::nk]` minus done trees). The evaluation ran on the same six cores.
  Times are not used anywhere (counts of nodes only); `wall_s` and the 30 s timeout status depend on the load.
- `ordereval` is compiled against the BDD package of c19edab (`evalcore/`, exported with
  `git archive c19edab core/include core/src/bdd.cpp`), the one the development sizes were measured with;
  main's package changed in Phase 2E (budget check before allocation, smaller initial tables), which could
  move peaks and caps.
- Evaluation settings as development: `--sift --exact 16 --cap 4000000 --time-cap 5 --sift-work 100000000`.

Steps (from the repository root):
1. `cmake --preset release && cmake --build --preset release` in `fta-dev-next`.
2. `python3 bench/orderstudy-heldout/mk_trees.py`
3. `bench/orderstudy-heldout/dump.sh` (output `dumps/`, not committed)
4. `python3 bench/orderstudy-heldout/collect.py <development modules.jsonl.gz>` (c19edab:
   `bench/orderstudy/results/modules.jsonl.gz`)
5. `python3 bench/orderstudy-heldout/features.py bench/orderstudy-heldout/results/modules.txt.gz bench/orderstudy-heldout/results/features.jsonl.gz`
6. `bench/orderstudy-heldout/evaluate.sh bench/orderstudy-heldout/results/modules.txt.gz bench/orderstudy-heldout/results/sizes --sift --exact 16 --cap 4000000 --time-cap 5 --sift-work 100000000`
7. `python3 bench/orderstudy-heldout/counts.py` -> `results/counts.md`

`features.py`, `ordereval.cpp` and `eval_shard.py` are copies of c19edab (eval_shard.py: binary path only);
`dump.sh`, `dump_shard.py`, `evaluate.sh`, `collect.py` are copies with the paths of this folder.

## Files (`results/`)

Formats as in `bench/orderstudy/README.md`. Differences: `modules.jsonl.gz` has `split` = `heldout`, `sets` =
`["wang-heldout"]` and **`dev`** = true when the module's key is a key of the development `modules.jsonl.gz`
(same record: same graph, input numbering and orders), so these modules can be excluded. `trees.jsonl.gz`:
status `timeout` = 30 s.

No held-out module has more than 1000 inputs (the largest has 992), so `modules.txt.gz` (all records, about
3 MB) is committed and `modules_n1000.txt.gz`, written by `collect.py` with identical content, is not. Not
committed: `dumps/` (raw dumps and per-shard status), `sizes.<shard>.jsonl` (merged in `sizes.jsonl.gz`),
`bin/`, `evalcore/`.

## Definitions of `counts.md`

As in the development analysis: A = modules with n >= 4 where all ten heuristic orders finished; NT = the part of
A whose ten sizes differ by more than 1 % (max / min > 1.01); no size = no heuristic order finished.

## The hook `FTA_DUMP_STUDY` on main

Same format and behaviour as in c19edab (`core/src/circuit.cpp`, `core/src/pdag.cpp`). On main `all_orders()`
also contains `min-span` (derived from the ten others); the hook writes the ten orders without it, so the
records stay those of the development dataset. When the variable is set, P6's order snapshot and
`build_modules` compute all four global orders (the wanted ones are unchanged); the result line is written per
module after the race and the full build (including Phase 2F's fallback). Checked: with and without the
variable, counters, probability and circuitNodes equal those of 1d3f9e5 on 10 development trees.
