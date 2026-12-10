# VibeFTA design

VibeFTA (command `vibefta`, version 1.0) computes the exact top-event probability of a static fault tree with
binary decision diagrams (BDDs), and from the same BDDs minimal cut sets, importance measures and a few related
quantities. This note describes how it works; the paper describing VibeFTA gives the background and the
references. The code is C++20, single-threaded by default, with no dependencies beyond the small libraries in
`third_party/` (`THIRD_PARTY.md`).

## Code layout

| Path | What |
|---|---|
| `core/include/vibefta/`, `core/src/` | the engine: model and readers (`model`, `io_*`), expressions (`expr`), the graph and its simplifications (`pdag`, `pdag_order`), the BDD package (`bdd`, `bdd_engine`), compilation and the heuristic race (`circuit`), cut sets (`mcs`, `zbdd`), importance, time-dependent quantities, analysis and report (`analysis`) |
| `cli/main.cpp` | the command-line interface |
| `wasm/vibefta_wasm.cpp` | the engine's entry point for the browser build (WebAssembly) |
| `web/` | the browser editor (`web/README.md`) |
| `tests/` | unit tests, the Python oracle and differential tests, the Aralia models and their published values |
| `bench/`, `docker/` | the benchmark harness, the tree generators, the records and their analysis, the images of the compared tools |

## The six steps

**Step 1: Read.** VibeFTA reads Open-PSA MEF XML, Galileo (`.dft`) and its own JSON format (`docs/FORMAT.md`).
It treats static fault trees only: dynamic gates are recognised and refused with a clear message. Gates may be
AND, OR, k-out-of-n, NOT, NAND, NOR, XOR and IFF; house events are constants; a basic event has a probability
(fixed or an expression of time) or a failure rate. CCF groups (beta-factor, MGL, alpha-factor, phi-factor) are
written out as independent basic events: each member becomes the OR of its independent failure and of the
common-cause events that include it. The tree becomes a graph (PDAG) in which a negation is a mark on an edge;
NAND, NOR and NOT become AND and OR with negated edges, house events become constants, identical gates are merged.

**Step 2: Simplify.** Six known simplifications run in this order; each can be switched off with
`vibefta analyze --disable <name>` (the older P-labels are accepted as aliases):

| | Simplification | Effect | `--disable` |
|---|---|---|---|
| S1 | coalescing | a gate whose only parent has the same type is merged into it | `coalesce` (P4; S1 and S5) |
| S2 | Boolean optimization | repeated occurrences of a shared event or gate are removed; up to three passes, each followed by S1 | `optimize` or `P9` |
| S3 | merging common arguments | gates of one type sharing two or more arguments get one new gate for them | `merge-common` (P7) |
| S4 | distributivity, absorption | AND(OR(a,b), OR(a,c)) becomes OR(a, AND(b,c)); AND(a, OR(a,b)) becomes a | `distributivity` (P8) |
| S5 | coalescing | as S1 (S3 and S4 create gates that can be merged) | `coalesce` (P4) |
| S6 | new modules | arguments of a gate that share no basic event with its other arguments are grouped under a new gate, a module | `new-modules` (P6) |

*S2-first rule.* VibeFTA always tries S2 first. Only if a module then does not fit into the largest node budget of
Step 5 does it repeat the analysis once from Step 2 without S2. If this also fails, the tree is unsolved and the
report says so (`error` in the result, never a crash).

**Step 3: Find modules.** All modules, including those made by S6, are found with the linear-time algorithm of
Dutuit and Rauzy. Each module is ordered and built on its own, inner modules first, and enters its parent as one
variable. `--disable modules` (P5) switches this off.

**Step 4: Order.** Six heuristics compute a variable order for the inputs of a module (its basic events and
inner modules). H1–H3 are computed once for the whole tree, before S3, S4 and S6, and restricted to each module;
H4–H6 work on the module graph (gates and inputs of the module, edges between gates and their arguments).

| | Name (`--var-order`) | Order |
|---|---|---|
| H1 | `dfs` | depth first from the top, arguments sorted by a fixed rule (independent of the names in the file) |
| H2 | `dfs-shared-first` | as H1, shared arguments first |
| H3 | `force` | FORCE on the whole tree, restricted to the module |
| H4 | `force-span` | FORCE on the module graph from four depth-first orders; the order with the smallest total cone span |
| H5 | `sloan` | Sloan's algorithm on the module graph, from a node far from the module's root |
| H6 | `rsloan-span` | Sloan's algorithm from six start nodes, each order reversed; the one with the smallest total cone span |

`--var-order <name>` uses one heuristic for every module instead of the race; `--var-order` also accepts a few
further orders kept for experiments (`vibefta analyze --help`).

**Step 5: Build, the heuristic race.** Each attempt builds a module's BDD with the order of one heuristic under a
*node budget* (live BDD nodes). The *progress* of an attempt is the number of the module's gates whose BDDs are
complete. Attempts run one at a time:

1. Round 1: all six heuristics one after another, H6 first, each with 2^16 nodes; the first attempt that
   completes the module wins.
2. Round 2: if none completes, all six again from scratch with 2^20 nodes, the one with the most progress first.
3. Rounds 3 and 4: the three attempts with the most progress continue to 2^22 nodes without starting again,
   then the two leading ones to 2^24.
4. Final round: the leading attempt continues to the full budget (`--node-budget`, default 5·10^7 nodes), then
   the other one. If both fail, the S2-first rule applies.

Until the final budget, an attempt also stops when its look-ups in the computed-results cache reach eight times
its node budget. Ties in progress are broken by the number of arguments already combined in the gate where the
attempt stopped. All decisions depend on counts, never on time, so the result does not depend on the machine.
`--race-policy u` is this race (the default); the other policies in `core/include/vibefta/circuit.hpp` are
experimental. `--portfolio` changes the heuristics raced and their order.

**Step 6: Evaluate.** A finished BDD is copied into compact arrays and the BDD package's memory is released.
The copies of all modules, linked through the module variables, form a *frozen circuit*. Evaluation is one pass
per module, inner modules first. Each node carries both P and 1−P, and a negated edge swaps them; no subtraction
occurs, so small probabilities keep their relative precision down to the smallest double. New basic-event
probabilities (time points, uncertainty samples) are evaluated on the same circuit without a new build.

## Quantities (`vibefta analyze --task ...`)

| Task | What |
|---|---|
| `probability` | exact top-event probability and its complement (default) |
| `gates` | the probability of every named gate |
| `mcs` | minimal cut sets from the BDDs into a ZBDD (Rauzy's minsol; negations ignored for non-coherent trees): count, rare-event sum, the `--top-k` most probable sets, `--cutoff` |
| `importance` | Birnbaum, criticality, Fussell-Vesely, DIF, RAW, RRW for every basic event and CCF member, by one forward and one backward pass over the circuit (no subtraction) |
| `curve` | unavailability at the time points of `--curve from:to:count` |
| `frequency` | unconditional failure frequency at the curve's time points (a lower bound for non-coherent trees) |
| `pfdavg` | average probability of failure on demand over the mission time |
| `mttf` | mean time to failure by numerical integration of the reliability (refused where it does not exist) |
| `uncertainty` | top-event probability under parameter uncertainty by sampling the distributions in the model (`--samples`, `--seed`) |

## BDD package

VibeFTA uses its own BDD package (`core/include/vibefta/bdd.hpp`), built for many small builds under a budget.
Negation is a mark on an edge. A build stops cleanly when it exceeds its node budget; between modules and race
attempts the manager is reset cheaply without clearing its tables; the cache is allocated in full only when a
build needs it. A k-out-of-n gate is built directly over its arguments with O(k(n−k+1)) operations. Dynamic
reordering by sifting is available (`--reorder sift`) but off by default.

For the comparison of BDD libraries, the module builds can also run on CUDD, Sylvan, OxiDD or BuDDy behind a
small interface (`--bdd-engine`, only in builds with the `engines` preset), and VibeFTA can record its BDD
operations as a trace for replay on each library (`--record-trace`); see `docs/ENGINES.md` and
`docs/BDD_TRACES.md`.

## Formats

- Risk-MEF JSON (`docs/FORMAT.md`): Open-PSA MEF concepts in plain JSON, read and written.
- Open-PSA MEF XML: fault trees, basic and house events, parameters, expressions, CCF groups; read and written.
- Galileo `.dft`: static gates, `lambda` and `prob`; read only.
- Reports: JSON (default) or text (`--format text`), structure in `docs/FORMAT.md` §8.

## Command line

```
vibefta validate <model>                  check a model and list problems (errors and warnings)
vibefta info <model>                      model statistics
vibefta convert <input> <output>          .xml output: Open-PSA XML; otherwise JSON (- for stdout)
vibefta analyze <model> [options]         see vibefta analyze --help
```

Main options of `analyze`: `--task`, `--top`, `--mission`, `--format json|text`, `-o`, `--var-order`,
`--race-policy`, `--portfolio`, `--disable`, `--node-budget`, `--top-k`, `--cutoff`, `--curve`, `--samples`,
`--seed`, `--threads` (modules compiled in parallel; results identical for any value), `--reorder*`,
`--bdd-engine`, `--record-trace`. `vibefta --version` prints the version.

## Browser editor

`web/` is a React and TypeScript editor for Risk-MEF JSON models. It draws the tree with an automatic layout
(layouts are never stored), edits it from the keyboard or the mouse, shows tables of basic events, parameters
and house events, a CCF group editor and a list of problems. The analysis runs the same engine compiled to
WebAssembly (`scripts/build_wasm.sh`) in a Web Worker, single-threaded, with a budget of 16 million BDD nodes per
module. Details in `web/README.md`.

## Testing

`scripts/check.sh` (in the `fta-dev` image, see the main README) builds the debug, sanitizer and release
configurations and runs:

- the unit tests (`tests/unit`, doctest), also on a small stack;
- a load test of the test corpora;
- differential tests against a separate Python program (`tests/oracle/oracle.py`) that enumerates all states
  of random models with up to about ten basic events in 40-digit arithmetic: all gate types, CCF groups,
  importance, cut sets, curves; also with simplifications switched off and with each heuristic alone;
- the published probabilities of the Aralia trees (`tests/oracle/test_aralia.py`).

The web editor has its own tests (`npm test`, `npm run typecheck`) and `tests/wasm/check_wasm.sh` checks that the
WebAssembly build gives the same reports as the native one.
