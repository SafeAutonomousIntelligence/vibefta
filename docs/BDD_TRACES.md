# Fault-tree BDD traces and the library replay benchmark (level A)

A *BDD trace* is the exact sequence of Boolean operations that VibeFTA executes against its BDD
package to build the BDDs of a fault tree: one record per variable, constant, NOT, AND, OR, XOR,
ITE and release, for the final (successful) build of every module with the variable order VibeFTA
chose. Replaying a trace on a BDD library makes every library do exactly the same work, so that
only the library calls are compared (level A, below). The traces are also a dataset for learning
variable orders: they record the order and the resulting BDD size per module.

## Levels of comparison

| level | what is compared | where |
|---|---|---|
| A | library calls only: the same operation sequence replayed on every library, in its native API | this document (`bench/bddreplay/`, `bench/results/bdd-replay/`) |
| B | A plus dynamic reordering (each library's own sifting) | not done; would need: the same trace replayed with reordering on, aligned triggers and limits (growth bound, max swaps, when to sift) per library, verification against the reference by function (node counts change with the order), and a report of each library's final order |
| C | the whole VibeFTA pipeline with `--bdd-engine` (order race, preprocessing portfolio, freeze) | docs/ENGINES.md, `bench/results/engines/` |

## Recording

```
vibefta analyze <tree> --record-trace <file>                     # the order VibeFTA chooses
vibefta analyze <tree> --var-order dfs --record-trace <file>     # a fixed order
```

After a successful compile, the module builds are run once more on the own package behind the
engine interface (`own-iface`) with each module's chosen order, on one manager without reset
between modules, and every operation is written to the file; `analyze()` then appends the atom
probabilities and the reference values. The recorded build must reproduce the compiled circuit
(same node count per module; otherwise the recorder fails). With the option off nothing changes:
the default code path (`OwnOps`) is untouched and the recording code is not executed (unit test
`tests/unit/test_trace.cpp` checks that results, circuit sizes and order choices are identical with
and without recording, and that a replay on the own package reproduces the reference node counts
and the probability bit for bit). Dynamic reordering (`--reorder`) cannot be combined with
recording.

## Format (`vibefta-bdd-trace 1`)

Plain text, one record per line, whitespace-separated; `#` starts a comment line. Ids are SSA
result ids: every operation result gets the next id (dense, increasing from 0), and an id is valid
until its `free` line.

```
vibefta-bdd-trace 1
vars <V>                        # variables of the manager: max inputs of a module (levels 0..V-1)
modules <M>
module <m> inputs <n> gates <g> outputs <o> order <k>   # k: index of the chosen portfolio order
input <level> atom <atom> <name>        # variable <level> of this module is basic event <name>
input <level> module <m'> <out>         # ... or output <out> of the earlier module m'
var <id> <level>                        # projection function of variable <level>
const <id> 0|1
not <id> <a>
and <id> <a> <b>                        # also: or, xor
ite <id> <f> <g> <h>
free <id>                               # last reference to <id> released
output <out> <id>                       # module output (kept until the end of the trace)
end
...                                     # further modules (children before parents)
root <r> module <m> <out> <neg> | root <r> atom <a> <neg> | root <r> const 0|1
nodes <m> <out> <ce> <plain>            # reference size of each module output (inner nodes):
                                        #   ce = with complement edges, plain = without (BuDDy, Adiar)
atom <a> <p> <q>                        # probability and complement of every atom used (%.17g)
expect <r> <P> <Q>                      # VibeFTA's result for root r (%.17g)
end-trace
```

Semantics: all modules share one manager; variable `<level>` of module *m* means its
`input <level>` (the same manager variable is reused by every module with its own meaning, which
is harmless because the modules' BDDs are only evaluated with their own inputs). The operation
sequence is exactly VibeFTA's: AND/OR gates as a left fold over the arguments sorted by
decreasing level, starting with the constant (`const 1` / `const 0`), negated arguments by `not`,
XOR as one `xor`, ATLEAST(k) by `ite` with the scheme of `Bdd::AtLeast` (deepest arguments first,
O(k·n) ITEs; since Phase 2C only the band of counts that can still reach k, O(k·(n−k+1)) ITEs, so
traces recorded before and after differ in their k-of-n operations), releases as soon as the last consumer is built. A replay holds one reference per
live id.

Probability (verification, timed separately): for each module, in order, a memoised traversal of
each output's BDD through the library's node API computes (P, Q) per node as VibeFTA's
`evaluate()` does, P = p·P(high) + q·P(low), Q likewise, complement edges swapping (P, Q); inputs
from the `atom` lines or from earlier modules' outputs. The root value must match `expect` within
a relative 1e-12 and every output's node count must equal the reference (`ce` for libraries with
complement edges, `plain` without); otherwise the run is *wrong*.

## Dataset

`bench/bddreplay/make_trees.py` lists the trees (`bench/bddreplay/trees.tsv`): the 84 trees of the
BDD-engine comparison plus a deterministic sample of larger trees from the Wang, OpenPRA and NCSU
corpora (per family the 3 largest files and the one at the 75th size percentile; 37 trees).
`bench/bddreplay/record.py` records two orders per tree, `auto` (the order VibeFTA chooses; the
per-module portfolio index is in the `module` line) and `dfs` (fixed depth-first order), into one
directory per tree:

```
<id>/meta.json        source path + sha256, VibeFTA commit, per order: status, CLI arguments, trace
                      file and size, operation counts, module summary (count, max inputs, gates,
                      chosen portfolio orders), node-count summary, reference probability,
                      VibeFTA's timing (informational: recorded 3 trees in parallel)
<id>/auto.trace.gz
<id>/dfs.trace.gz
index.json            status of every tree and order
```

The order itself (basic event per level and module) and the per-output node counts are in the
trace (`input` and `nodes` lines). Further orders can be added as further `<order>.trace.gz` files
(add a name and its CLI arguments to `ORDER_ARGS` in record.py); for learning orders, each
(module, order) pair gives the BDD size (`nodes` lines) and the operation count.

The dataset in `bench/bddtraces/` (recorded with the commit that added the recorder, on
c5227af): of 121 trees, 80 have an `auto` trace and 78 a `dfs` trace (158 traces, 25.9 MB
gzipped, 145 MB as text). Not recorded: the 14 trees VibeFTA does not solve within its node budget
(nus9601, random_scram_21–35 except 24/25 — the same as in the engine comparison), the large
sample trees that exceed the 50M-node budget or the 150 s recording timeout (26 of 37:
openpra-2to100k, -c1, -c7, -voter, most of ncsu and two Wang trees), and random_scram_prob/random_158,
whose recording needs more than the 3 GB container (VibeFTA alone peaks at 2.7 GB on it); `dfs`
additionally fails on wang/ft69 and openpra-ccf/BE_750_1_CCF. The larger trees in the dataset are
therefore mostly the hard Aralia, SCRAM and Coyan trees plus 11 of the sample (Wang ft69 and ft963, OpenPRA 1to5k and 1to50k up to 50 000 gates, two CCF trees).

## Replay drivers (`bench/bddreplay/`)

One program per library, each in the library's native API and without a shared virtual interface:
`own.cpp` (VibeFTA's `bdd.hpp` used directly), `cudd.cpp`, `buddy.cpp`, `sylvan.cpp` +
`sylvan_ops.c` (the loop runs inside one Lace task), `oxidd-replay/` (Rust, OxiDD's `BCDDFunction`
API, release build with fat LTO), `adiar.cpp`. `trace.hpp` holds the untimed parts shared by the
C/C++ drivers (parsing, verification, output); the Rust driver has its own copy of the same logic.

Protocol per run (one process): read the whole trace into memory (untimed) → create the manager
(timed separately: `init_ms`) → execute the operations (`build_ms`, the only number compared) →
probability by the memoised traversal (`prob_ms`, separately) → verification. One manager per
tree, all modules in it, no reset; references released at `free`; garbage collection and table
growth by each library's own policy; dynamic reordering off; no node limit (only the 60 s timeout
and the 3 GB container limit, plus the equal-memory budget in config *equal*).

Configurations (`config=`; M = `mem_mb`, default 2048 MiB, the equal-memory budget):

| library | defaults (a) | equal memory (b) | tuned grid (c) |
|---|---|---|---|
| own | `Bdd()`: unique table from 2^16 slots, doubling at 70 % load; AND cache = slots/2, ITE cache = slots/8; mark & sweep GC when the arena reaches 1M nodes, then at 2× live | same, run fails ("memory") when arena + unique table + caches exceed M | `and_div` ∈ {1, 2, 4}, `ite_div` ∈ {4, 8, 16} (6 points) |
| CUDD 3.0.0 | `Cudd_Init(V, 0, CUDD_UNIQUE_SLOTS, CUDD_CACHE_SLOTS, 0)` | as bdd-benchmark: `maxMemory` = M in `Cudd_Init`, plus `Cudd_SetMaxMemory(M)` as a hard limit | `unique` ∈ {256, 4096} slots per subtable × initial `cache` ∈ {2^18, 2^20, 2^22} |
| BuDDy 2.4 | `bdd_init(1000000, 10000)` (the manual's "typical" values for large examples), BuDDy's default growth (≤ 50 000 nodes per resize), fixed caches | as bdd-benchmark: fixed node table and caches filling M (24 B/node, 6 caches of 16 B entries), cache = nodes/64, `bdd_setmaxincrease(0)` | initial `nodes` ∈ {2^20, 2^23} × cache `ratio` ∈ {1, 4, 16}, plain doubling |
| Sylvan 1.9.4 | `sylvan_set_sizes(2^22, 2^26, 2^22, 2^26)` (Sylvan's examples/simple.cpp), 1 Lace worker | as bdd-benchmark: `sylvan_set_limits(M, 1, d)` with the initial tables ≈ 1 MiB | `ratio` (table:cache = 2^ratio) ∈ {0, 1, 2} × `initial` (2^initial times smaller at start) ∈ {4, 10} |
| OxiDD 0.13.0 | no default exists (node capacity is a mandatory hard limit): same as *equal* | as bdd-benchmark: M split into inner-node capacity (16 + 8/0.75 B each) and apply cache (16 B entries), 64 nodes per cache entry | `cache_ratio` (capacity : cache entries) ∈ {2, 4, 16, 64} |
| Adiar 2.1.1 | `adiar_init(128 MiB)` (README) | `adiar_init(M)` | not tuned (no table or cache to size) |

The tuned configuration is chosen per library on a training third of the trees (every third tree
of the sorted list with an `auto` trace, `bench/bddreplay/train.tsv`) by the smallest sum of build
times in one round (a failed run counts 120 s), and then measured on the disjoint rest
(`eval.tsv`) — the own package included.

Build: `docker build --cpuset-cpus 4-9 --memory 3g -f docker/bddreplay.Dockerfile -t
vibefta-bddreplay bench/bddreplay`, then `bench/bddreplay/build.sh` in the image (VibeFTA, the
drivers; clang-18 `-O3 -DNDEBUG -ffp-contract=off` for every C/C++ driver; the libraries are the
static `-O3` builds of the image; Rust 1.91.0 release + LTO for OxiDD; versions pinned in
docker/engines.Dockerfile, docker/bddreplay.Dockerfile and `oxidd-replay/Cargo.lock`).

Replay one trace: `build/bddreplay/replay-<lib> <tree>/auto.trace.gz [config=defaults|equal|tuned]
[mem_mb=2048] [<knob>=<value> ...]` prints one JSON line (status, times in ms, peak RSS).

Measurement: `bench/bddreplay/run_all.sh` (all steps; `measure.py` for the replays, `tune.py`
for the grid choice, `overhead.py` for the level-C pipeline runs) in a container pinned to one
core; tables by `summarize.py` and `summarize_pipeline.py`; results in
`bench/results/bdd-replay/report.md`.

Result in brief (2026-11-08, 80 trees, 5 rounds; details, noise and limits in the report): every
replay on every library verified (node counts and probability). By the per-tree ratio to the
fastest library, CUDD is fastest in all configurations (geo-mean ratio 1.03–1.04 with defaults
and equal memory); OxiDD has equal or slightly smaller sums on the substantial trees; the own
package is at 1.68–1.73× the fastest per tree (1.31× with a tuned AND cache); Sylvan 3.2× (equal
memory), BuDDy 1.9× (defaults, 6 timeouts) to 10× (equal memory, preallocated 2 GB), Adiar two to
three orders of magnitude slower on these workloads (9 timeouts).

Phase 2 (2026-11-17, `bench/results/bdd-phase2/README.md`): the own package after the
optimisation (CUDD's cache rule for operands referenced once, leaner AND/ITE loops) on the 71
development traces: build sum 16.2 → 10.5 s (CUDD 13.9 s), geo-mean ratio to the fastest per tree
1.72 → 1.13 (CUDD 1.04); on the 9 OpenPRA test traces 2.60 → 1.54 s (CUDD 1.62 s).

## Comparison with bdd-benchmark

S. C. Sølvsten's community benchmark (github.com/SSoelvsten/bdd-benchmark, read at commit 3c521e1,
2026-03-21) compares Adiar, BuDDy, CAL, CUDD, LibBDD, OxiDD and Sylvan on generated problems
(apply, CNF, game of life, Hamiltonian cycle, MCNet, picotrav, QBF, queens, relational product,
tic-tac-toe). Aligned with it here:

- **Equal memory** (`config=equal`): one budget M for every library, converted by its sizing rules
  (CUDD `maxMemory`; BuDDy fixed node table and caches, no growth; Sylvan `sylvan_set_limits` with
  table : cache = 2 : 1 starting at about 1 MiB; OxiDD node capacity and apply cache at 64 nodes per
  entry; Adiar `adiar_init(M)`). M = 2048 MiB here (bdd-benchmark's default is 128 MiB; its runs
  typically set M explicitly). Additions: CUDD also gets `Cudd_SetMaxMemory(M)` as a hard limit, and
  the own package fails when its arena + tables exceed M.
- **Native API, compile-time binding**: bdd-benchmark binds each library through a C++ adapter
  class used as a template parameter (no virtual calls); here each library has its own driver.
- **Initialisation timed separately**, single thread, dynamic reordering off, Sylvan's operations
  inside one Lace task, garbage collection by each library's own policy.

Differences:

- The workload is a recorded operation sequence (fault-tree gates: many small applies, one
  manager for many modules, results released at their last use) rather than a problem generated
  inside each adapter; the verification (node counts, probability) is untimed.
- OxiDD is used through its native Rust API (bdd-benchmark uses the C++ bindings over the C FFI),
  with BCDDs (complement edges; bdd-benchmark has separate BDD and BCDD variants of CUDD and OxiDD,
  the BCDD one corresponds to this setting).
- BuDDy cache size: bdd-benchmark's `cache_size()` computes a memory-bounded value but returns
  `nodes/32` (the bound is not used, so table + caches slightly exceed M); here `nodes/64`, which
  stays within M.
- Library versions: CUDD 3.0.0 from ivmai/cudd (bdd-benchmark: the SSoelvsten/cudd fork),
  Sylvan 1.9.4, OxiDD 0.13.0 (bdd-benchmark at that commit: OxiDD 0.11.2), BuDDy and Adiar at the
  same commits as bdd-benchmark (5aca063, c27e1c2).
- CAL and LibBDD are not included (not part of this study's library set; LibBDD has no complement
  edges and no garbage collection, CAL is breadth-first and was not requested).
- Not done: a cross-check running one of bdd-benchmark's problems through these drivers (it would
  need a generator of that problem in the trace format plus reference values; not cheap).
