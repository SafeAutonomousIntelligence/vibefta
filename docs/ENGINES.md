# Pluggable BDD engines (BDD-library comparison)

VibeFTA can run its whole pipeline with a different BDD package for the module builds, so that BDD
libraries can be compared on fault-tree workloads with everything else identical: input reader,
preprocessing (PDAG passes, modules), variable orders, the order portfolio, the frozen circuit and
every quantity computed from it (probability, importance, cut sets, curves, ...).

```
vibefta analyze model.xml --bdd-engine own|own-iface|cudd|sylvan|oxidd|buddy [--bdd-engine-threads N]
vibefta analyze model.xml --bdd-engine cudd-direct      # research option, see "Level A and level C"
```

`own` (default) is VibeFTA's package (`bdd.hpp`), used directly. Its code path is unchanged:
results of the default build are bit-identical to the version before engines existed (checked on
all Aralia trees except nus9601, with probability, importance, cut sets, gate values, 4 threads and
sifting). `own-iface` is the same package behind the engine interface (tests the generic path in
every build). The external engines exist only in builds with `VIBEFTA_WITH_<ENGINE>=ON`, i.e. in the
`vibefta-engines` Docker image; the default build does not depend on them.

```
docker build --cpuset-cpus 4-9 --memory 3g -f docker/engines.Dockerfile -t vibefta-engines docker
docker run --rm -v "$PWD":/work -w /work vibefta-engines \
  bash -c 'cmake --preset engines && cmake --build --preset engines'   # -> build/engines/vibefta
```

## Interface (`core/include/vibefta/bdd_engine.hpp`)

`BddEngine` is the minimal set of operations the module build needs:

| group | operations |
|---|---|
| manager | `reset(num_vars, node_budget)`: fresh, history-independent manager; variable *i* at level *i* (static order, reordering off) |
| functions | `var(i)`, `constant(b)`, `Not`, `And`, `Or`, `Xor`, `Ite`; every result is an owned handle, `copy` / `release` manage references |
| budget | an operation throws `BudgetExceeded` when the library's live-node count exceeds the budget; `live_nodes()`, `peak_nodes()` |
| traversal | `terminal(f)`, `top_level(f)`, `cofactors(f)` (borrowed handles) |
| context | `run(work)`: executes the module builds where the library needs them (inside a Lace worker for Sylvan) |

`ATLEAST(k)` is built by the caller from `Ite` with exactly the scheme of the own package (deepest
arguments first, `O(k·n)` ITEs), so all engines perform the same sequence of Boolean operations:
AND/OR gates as a left fold over the arguments sorted by decreasing level, XOR, ATLEAST by ITE.

`build_module` (core/src/circuit.cpp) is a template over the operation set: `OwnOps` (the own
package, inlined, garbage collection from the live values between gates, sifting available) and
`EngineOps` (any `BddEngine`). The final BDD of an external engine is frozen by
`freeze_engine`, which walks the function graph and rebuilds it in VibeFTA's canonical form
(complement edges, regular high edge, hash-consed). The circuit is therefore the same node set
whatever the library's convention (CUDD: same form; Sylvan: complement edges with a regular low
edge; BuDDy: no complement edges; OxiDD BCDD: complement edges): with the same variable order every
engine yields the identical circuit and bit-identical probabilities (unit test
`tests/unit/test_engines.cpp`).

## Fairness and determinism

- **Same algorithm on every engine.** The per-module order portfolio (all orders race at 64K and
  1M live nodes; the order with the most gates built gets the full budget) and the preprocessing
  portfolio of `compile()` (P9 at full budget, then without P9 at full budget; until Phase 2: 256K
  nodes without P9 first) run on
  the selected engine itself, with that engine's own live-node counts. Choice documented here:
  racing on the own engine and then building with the external one would time the external
  library only on the winner, which is not how a tool built on that library would behave. The
  consequence is that an engine may choose another order for a module than the own engine (counted
  in the evaluation as "orders differ"); its probabilities then agree to rounding (≤ 1e-15
  relative on Aralia), not bit for bit.
- **Same budget**: the node budget (`--node-budget`, default 50M) is passed to every engine.
  How it is enforced differs (approximate is enough for the race, but it influences which order
  wins):

  | engine | budget mechanism | what counts |
  |---|---|---|
  | own | allocation throws | allocated nodes incl. garbage until the GC between gates |
  | cudd | `Cudd_SetMaxLive`, operation returns NULL | unique-table keys (dead nodes until CUDD's GC) |
  | buddy | `bdd_setmaxnodenum`, error `BDD_NODENUM` | node table size (BuDDy collects before growing) |
  | oxidd | `inner_node_capacity` of the manager (invalid result) | node store (hard limit) |
  | sylvan | no node limit in Sylvan; checked after each operation against the live count of the last garbage collection | live nodes at GC (the table grows only after a GC finding it half full; reset sets it to about 2·min(budget, 1M)) |

  Sylvan therefore detects an exceeded budget later (an operation always completes); its unique
  table is capped at 2^27 nodes (3 GB) and the cache at 2^25 entries.
- **Single thread** unless asked: external engines compile modules sequentially (one manager,
  reset between attempts); Sylvan runs with 1 Lace worker and OxiDD with 1 thread by default
  (`--bdd-engine-threads N` for their parallel modes; the own engine has `--threads` for modules).
- **Static order, no reordering** in every library (CUDD `Cudd_AutodynDisable`, BuDDy
  `BDD_REORDER_NONE`, Sylvan and OxiDD never reorder unless asked). `--reorder` (own sifting) is
  refused with an external engine; an optional `--bdd-engine-reorder` experiment was not added
  (not trivial: the frozen circuit would need each library's final permutation).
- **Library defaults** otherwise (table and cache sizes as documented defaults or growth from
  small initial sizes): CUDD `Cudd_Init(n, 0, CUDD_UNIQUE_SLOTS, CUDD_CACHE_SLOTS, 0)`; BuDDy initial
  table min(budget/2, 64K) nodes, doubling, operator caches as large as the node table
  (`bdd_setcacheratio(1)`, comparable to the own package's AND cache; with ratio 4 Aralia cea9601
  did not finish in 10 minutes, with 1 it takes 4 s), errors leave the operation by `longjmp`; OxiDD apply cache = half the node
  capacity, clamped to [64K, 16M]; Sylvan tables as above.
- **Timing** (diagnostics only, never a decision): `timingMs.bdd` = all module BDD builds incl. the
  race and the freeze, `timingMs.freeze`, `timingMs.bddModules` = per module (≥ 1 ms) build time
  and chosen order; `stats.bddEngine`, `stats.bddEngineVersion`, `stats.bddPeakNodes` (the engine's
  own peak count).
- Cut sets (ZBDD), importance, curves etc. work from the frozen circuit and are identical code for
  every engine.

## Libraries

| engine | version (pinned) | licence | build |
|---|---|---|---|
| CUDD | 3.0.0, github.com/ivmai/cudd tag cudd-3.0.0 = f54f533 | BSD-3-Clause | autotools, clang-18 -O3 |
| Sylvan | 1.9.4 = 0e60094 (Lace 1.5.3 = 0ece9a3 via FetchContent) | Apache-2.0 | CMake Release, clang-18, no GMP, no stats |
| OxiDD | 0.13.0 = 1edfce7 (crate oxidd-ffi-c, default features: index manager, multi-threading, direct-mapped apply cache) | MIT OR Apache-2.0 | Rust 1.91.0 `cargo build --release`, header by cbindgen 0.29.0 |
| BuDDy | 2.4, github.com/SSoelvsten/BuDDy 5aca063 | BuDDy licence (permissive; keep notice) | CMake Release, clang-18 (examples removed) |
| CacBDD | — | no licence file found with any public source | not built |
| Adiar | 2.1.1 (MIT) | MIT; depends on TPIE (LGPL-3.0) and Boost | not built: external-memory design without shared nodes or a public node-level traversal; see below |

Adapters: `core/src/engines/{cudd,sylvan,oxidd,buddy}.cpp` (+ small C shims for Sylvan's Lace
tasks and for BuDDy's C API without its C++ wrapper). Only documented API calls are used, plus, for
Sylvan, the table/cache size accessors of `sylvan_int.h` that its own resize hook uses.

## Verification (2026-11-06)

- Default build (`scripts/check.sh`, image fta-dev-next): all checks pass. Own path bit-identical
  to main: 43 Aralia trees (nus9601 excluded) × {probability; probability+importance+mcs+gates;
  `--threads 4`; `--reorder sift --reorder-at 4096`}: 166 report pairs identical except timing
  (2 runs of das9701 time out at 120 s in both builds).
- `tests/unit/test_engines.cpp`: with a fixed order every engine gives the same circuit node count
  and bit-identical P and Q as the own package (5 Aralia trees); budget exhaustion and reuse.
- Oracle differential tests (150 seeds, all passes and orders) and the 42 Aralia golden values with
  `FTA_EXTRA_ARGS="--bdd-engine <e>"`: 2466 passed for own-iface, cudd, sylvan, oxidd, buddy.
- `bench/engines/verify_engines.py` (Aralia except nus9601; probability, importance, cut sets,
  gate values vs own): max relative difference of P 0 for own-iface, cudd, oxidd, buddy and
  3.1e-16 for sylvan. Sylvan differs on four trees, all through the *preprocessing* portfolio of
  `compile()`: its coarser budget check lets the first, P9-free attempt (256K nodes) succeed where
  the other engines go on to the P9 attempt. Cut-set counts agree; the top-20 lists of edfpa14p,
  edfpa15p, edfpa15r differ (ties/order of equal-probability sets). On edfpa15b the value of gate
  `g2` differs: 0.346448 (Sylvan, and own with `--disable P9`, and own with `--top g2`) vs 0.353225
  (own default with P9 and modules). **This is a defect of the own pipeline (P9 with observable
  gates), not of an engine**: the top-event probability is right in both, but a gate value reported
  by `--task gates` after P9 is wrong. To be fixed separately.

## Level A and level C

This document describes **level C**: the whole VibeFTA pipeline with another BDD package for the
module builds. It answers "how fast is VibeFTA with library X", not "how fast is library X": the
order race and the preprocessing portfolio run on each engine (with that engine's node counting,
so another order or another preprocessing variant may win), the conversion of the final BDDs into
circuits (`freeze_engine`), manager resets per module and race attempt, and the adapter's handle
bookkeeping are all part of `timingMs.bdd`.

**Level A** (docs/BDD_TRACES.md) compares the libraries alone: VibeFTA records the exact operation
sequence of its final module builds (`--record-trace`), and one replay driver per library, in the
library's native API, executes it with only the library calls clocked. (Level B, dynamic
reordering inside each library, is not done.)

Two further options serve the comparison of the two levels:

- **Overhead split** (build preset `engines-timing`, `-DVIBEFTA_ENGINE_CALL_TIMING`): a clock
  around every `BddEngine` call (and the engine's creation and resets); the report then has
  `timingMs.engineCalls`, `raceCalls`, `retryCalls`, `engineReset`, besides `race` (discarded
  race attempts) and `retry` (failed preprocessing attempts), which every external-engine run
  reports. Default builds contain no clock.
- **`--bdd-engine cudd-direct`** (research option, CUDD builds only; not the default path): CUDD
  called directly like `OwnOps` (no virtual interface, `CuddOps` in circuit.cpp), the per-module
  order race on the own package (its result is discarded), then the final build of every module
  on one CUDD manager without resets, the freeze timed separately (`timingMs.race`, `freeze`).
  CUDD was the fastest library at level A (bench/results/bdd-replay/report.md).

Results (bench/results/bdd-replay/report.md; 79 trees solved by every engine, sums of per-tree
medians of 3 rounds, one core): BDD build (`timingMs.bdd`) own 46.6 s, own-iface 57.5 s, cudd
79.2 s, cudd-direct 61.2 s, oxidd 64.8 s, buddy 107.8 s, sylvan 128.5 s. Of CUDD's 79.0 s in the
timing build, 55.3 s are library calls of the final builds — 33.7 s of them `Cudd_Init`/`Cudd_Quit`
for the manager reset per module and race attempt — 10.3 s discarded race attempts, 13.0 s freeze
and 0.4 s adapter bookkeeping (the other engines are split the same way in the report). The final
builds' operations replayed at level A (one manager, no resets) take 16.9 s (defaults, 74 trees)
and 23.1 s (equal memory, 80 trees) on CUDD, against 19.3 s and 31.4 s on the own package. `own` vs `own-iface` (the same package behind the interface): 46.6 vs 57.5 s, of
which the freeze is 2.0 vs 14.1 s (`freeze_engine` is a hash-map based walk through the
interface; `freeze` reads the own arena directly). With cudd-direct, 27.7 s are the race on the own
package (its builds are discarded) and 12.7 s the freeze, leaving about 21 s for CUDD's final
builds.

## Evaluation

See `bench/engines/` (driver, tree list, summary) and `bench/results/engines/report.md` (84 trees,
60 s, 3 GB, one core, two alternating rounds). Trees solved by every engine (68): analysis /
BDD-build sums own 46.0 / 25.5 s, CUDD 54.0 / 35.1 s, BuDDy 56.1 / 36.4 s, OxiDD 74.4 / 27.0 s,
Sylvan 92.1 / 53.1 s. Solved: own, CUDD, OxiDD 70; BuDDy 69; Sylvan 68.
