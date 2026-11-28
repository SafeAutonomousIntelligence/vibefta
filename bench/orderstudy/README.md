# Variable-order study: module dataset, features, order evaluator, reference orders

Steps B2 and the reference-order part of B3 of `research/order_rules_plan.md` (main checkout). The task
studied: input = one fault-tree module after VibeFTA's preprocessing, output = its BDD, decision = the
variable order. Everything here counts BDD nodes (machine independent); times are diagnostics only.

## Pipeline

All runs in the `fta-dev-next` image, one container per core (cores 4-7, 3 GB each); data read-only
from the main checkout (`benchmarks/external`, `bench/converted`).

1. `build/release/vibefta` (`cmake --preset release` in the image).
2. `bench/orderstudy/dump.sh core robotics wang200 ncsu openpra` - runs VibeFTA with default settings and
   `FTA_DUMP_STUDY=<file>` on every tree of `trees/full-<set>.tsv` (copied from the Phase 2 runs), 60 s per
   tree (`dump_shard.py`). Output `dumps/<set>/<tree>.txt` and `dumps/status.<set>.<shard>.jsonl` (not
   committed; regenerate). The module records are written before the BDD builds, so trees that time out
   still contribute their modules (their result lines are missing: `no_result`).
3. `python3 bench/orderstudy/collect.py` - dataset: `results/modules.txt.gz`, `results/modules.jsonl.gz`,
   `results/trees.jsonl.gz` (duplicates removed).
4. `python3 bench/orderstudy/features.py` - `results/features.jsonl.gz`.
5. `bench/orderstudy/evaluate.sh bench/orderstudy/results/modules.txt.gz bench/orderstudy/results/sizes --sift --exact 16 --cap 4000000 --time-cap 5 --sift-work 100000000`
   - compiles `bin/ordereval` and evaluates every distinct module (`eval_shard.py`, resumable by key):
   `results/sizes.jsonl.gz`.
6. `python3 bench/orderstudy/report.py` - `results/report.md`, `results/table.tsv.gz`.

## The dump hook `FTA_DUMP_STUDY` (core)

`core/src/circuit.cpp` (format comment there) and `core/src/pdag.cpp`. When the variable is unset nothing
changes (no extra work, no extra output). When set, VibeFTA additionally computes all ten static orders of
every module (`PdagOptions::all_orders()`: dfs, dfs-shared-first, force, dfs-heavy, dfs-light, dwa,
force-span, sloan, level, topo) - the global ones (dfs, dfs-shared-first, force, topo) from the same
global positions as the race uses - and appends per module and per preprocessing attempt:

```
module <attempt> <index> inputs <n> gates <g> outputs <o> p9 <0|1>
inkind <per input: e = basic event, m<j> = output of module j>
horder <name> <n input indices, top variable first>      (10 lines)
portfolio <the raced orders, in race order>
gate and|or|xor|atleast <k> <m> <lit_1> ... <lit_m>     (children before parents)
output <lit>
end
result <attempt> <index> status ok|failed chosen <name> circuit <nodes> peak <nodes>   (after the build)
```

Inputs are numbered in the module's canonical depth-first order; a literal is `2*ref + negated`, with
`ref < n` an input and `ref >= n` gate `ref - n`. The older hook `FTA_DUMP_MODULES` (headroom study) is
unchanged.

## Dataset files (`results/`)

- `modules.txt.gz` - one record per distinct module: `key <key>`, `module 0 0 inputs <n> gates <g>
  outputs <o>`, then the dump record without the tree-specific header (`inkind` reduced to `e`/`m`).
  This is the input format of `ordereval` (extra `order <label> <perm>` lines are evaluated too).
  About 42 MB compressed, so it is not committed (regenerate with steps 2-3: about 3 h on 4 cores, most of
  it the 60 s timeouts). `modules_n1000.txt.gz` (committed) has the same records for the 6596 modules
  with n <= 1000; the 511 larger ones (n > 1000) are only in the full file.
- `modules.jsonl.gz` - per distinct module: `key`, `iso` (isomorphism class), `n`, `gates`, `outputs`,
  `split` (dev / test / dev+test), `families`, `sets`, `occ` (every occurrence: set, family, tree,
  attempt, module index, p9, and VibeFTA's `status`, `chosen` order, `circuit` size and `peak`, or
  `no_result` for modules of runs that timed out).
- `trees.jsonl.gz` - per tree: set, family, split, run status (`ok`, `error` = no result, e.g. node budget
  or memory, `timeout` = 60 s), wall time, modules dumped, preprocessing attempts.
- `features.jsonl.gz` - see below.
- `sizes.jsonl.gz` - ordereval output per module (below).
- `exact_cost.jsonl.gz` - the exact-search cost measurements (n = 16 ... 22; `exact_cost.py` on
  `results/exact_cost_modules.txt`, a hand-picked selection of 6 development modules; table in report.md).
- `sizes.<shard>.jsonl` - per-shard intermediates of `sizes.jsonl.gz` (not committed).
- `table.tsv.gz` - one row per module: sizes and peaks of the 10 heuristics, sifting, exact, best known,
  VibeFTA's chosen order and its size.

Duplicates: two module occurrences are the same distinct module when their records are identical after
dropping the header and sub-module indices (same graph, same input numbering, same orders - so every
evaluation agrees). `iso` groups modules that a 3-round Weisfeiler-Lehman refinement of the module graph
(gate type, k, polarity, input kind) cannot tell apart, i.e. isomorphic under renaming of inputs and gates
up to hash collisions; it is a grouping key for weighting, not used for the evaluation.

## Features (`features.py`)

Module level (`module`):

| feature | definition |
|---|---|
| inputs, events, submodule_inputs, submodule_share | module inputs; basic events; outputs of sub-modules (one BDD variable each); their share |
| gates, outputs | internal gates; outputs (root + observable gates) |
| gates_<op>, share_<op> | count and share of and / or / atleast / xor gates |
| atleast_k_mean/max, atleast_n_mean/max, atleast_ratio_mean | k-of-n gates: k, number of arguments n, k/n |
| branching_mean/max | arguments per gate |
| edges | argument occurrences (sum of gate arities) |
| negation_share | negated literal occurrences / all (arguments and outputs) |
| shared_input_share, shared_gate_share | share of inputs / gates with more than one parent occurrence |
| input_parents_mean/max | parent occurrences per input |
| excess_edges, reconvergence | edges beyond a forest: edges - (nodes - roots); its share of all edges (0 = tree) |
| input_depth_mean/max, depth_max | longest path from an output to an input / to any node |
| width_max, width_level_count | nodes per depth level (longest-path depth): maximum; number of levels |
| dfs_span_total, dfs_span_norm | total cone span of the dfs order: sum over gates of (last - first position of the inputs below); normalised by gates * (n - 1) |
| cone_size_mean/max | inputs below each gate (support size) |
| sym_groups, sym_share | groups of >= 2 inputs with identical parent occurrences (same gates, same polarities; cheap sufficient test for symmetric variables); share of inputs in such a group |

Variable level (`vars`, one list per feature, indexed by input):

| feature | definition |
|---|---|
| kind | `e` basic event, `m` sub-module output |
| parents | parent occurrences |
| depth_max, depth_min | longest / shortest path from an output |
| parents_and/or/atleast/xor | parent occurrences by gate type |
| negated_uses | negated occurrences |
| parent_cone_min | smallest support size among the parent gates (size of the tightest enclosing sub-tree) |
| parent_arity_min | smallest arity among the parents |
| sym_partners | inputs with identical parent occurrences (symmetric partners by the cheap test) |

## Order evaluator `ordereval.cpp`

Builds a module with VibeFTA's own BDD package (`core/src/bdd.cpp`) under a given order exactly as
`build_module()` in `core/src/circuit.cpp` does for a static order (gate sequence, argument sorting,
ATLEAST scheme, garbage collection between gates). Per order: `size` = nodes of the final shared BDD of
the module outputs including the terminal (= VibeFTA's circuit size), `peak` = maximum live nodes of the
package during the build (garbage included until collected, as in VibeFTA), or `capped` (`nodes`: node cap,
`time`: time cap per build; this dataset: 4M nodes, 5 s). Deterministic except for the time cap and the reported `ms`.

- `--sift`: rebuilds with the smallest heuristic order and sifts the final BDD to convergence (own
  package, Rudell's sifting, max growth 1.2, up to 50 passes, work cap in node visits; this dataset 1e8): `sift.size`,
  `sift.order`, `sift.capped`.
- `--exact N`: exact minimum for modules with n <= N, by the Friedman-Supowit dynamic programming over
  variable subsets on truth tables: the nodes labelled x below a set S of variables are the distinct
  subfunctions f|S=a (all outputs, up to complement) that depend on x. Pruned by the best size found so
  far (upper bound) and one node per essential variable (lower bound); if the best heuristic size meets
  the lower bound, the result is `ok_lower_bound` without search. The optimal order is rebuilt with the
  BDD package as a check (`check_size` = `size`). Caps: `--exact-mem` MB of tables (default 2000),
  `--exact-time` s (default 600); `--exact-noub` disables the upper bound (cost measurement).
  Measured cost (report.md, section 4): n = 16 about 0.1 s / 14 MB with the bound (0.45 s / 28 MB
  without), n = 18 1.2 s / 172 MB (5 s / 315 MB), n = 19 9 s / 1.0 GB (21 s / 1.5 GB), n = 20 5-9 s /
  1.0-1.3 GB with the bound and over 2.4 GB without, n = 22 over 2.4 GB. Memory (truth tables of the
  cofactors of two subset layers) is the limit, not time; a BDD-based representation of the cofactor
  sets would be needed beyond about 20 inputs.

Output (`sizes.jsonl.gz`), one line per module:
`{"key", "n", "orders": {<heuristic>: {"size", "peak", "ms"} | {"capped", "peak", "ms"}},
"sift": {"from", "size", "before", "swaps", "passes", "work", "capped", "ms", "order"},
"exact": {"status", "size", "ms", "peak_mb", "subsets", "pruned", "check_size", "order"}}`.
Orders are lists of input indices, top variable first.

## Not done in this version

- CUDD sift-converge as a second best-known reference (bench/headroom/headroom.cpp can do it).
- Rule switches of B3 (the heuristics split into single rules).
- Random restarts as a further best-known reference.
- Exact optimum above 16 inputs in the dataset (the limit is the user's choice; costs above).
