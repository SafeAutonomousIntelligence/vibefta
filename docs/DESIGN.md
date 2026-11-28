# VibeFTA (command `fta`) — Design Document

| | |
|---|---|
| Version | **v4** — 2026-11-05 — simplified after the format/solver discussion with the user |
| Principle | **AK47: simple but working.** Every concept must earn its place. |
| Companion | `docs/FORMAT.md` (Risk-MEF JSON v1.0) |
| History | v1–v3 and reviews R1–R3 in `docs/design_reviews/`. Verified mathematics carried over; machinery not needed now removed. |

> **Provenance rule.**
> - Algorithms come from the literature, plus *reading* SCRAM and Storm source (GPL) for ideas. Their code is never copied or ported.
> - XFTA is a black box, timed **only for final reports**.

---

## 1. Goals

1. **Exact, trustworthy results.** Every number is labelled `exact`, `truncated`, `bounded` or `estimated`. Unsupported combinations are refused with a clear message.
2. **Fast.** Measurably faster than SCRAM, Storm-dft, Coyan, PRAXIS (and XFTA in the final report). Speed comes from the backend, not from the file format.
3. **Human-readable model format**: Open-PSA MEF concepts in plain JSON (FORMAT.md).
4. **Beautiful, friendly web editor** with automatic layout. The editor is developed early, in parallel with the engine.
5. **Embeddable module** of a future Hybrid Causal Logic platform, with dynamic fault trees as the next step.

### User decisions (2026-11-05)

| Topic | Decision |
|---|---|
| Format | human-readable Risk-MEF JSON, plain `.json`, no stored layout |
| Name | tool and library `fta` (later a module of a larger platform) |
| Engine | **BDD first**; a second exact engine (model counting or decision-DNNF) only if benchmarks show it is needed (review checkpoint) |
| Non-coherent minimal cut sets | ignore negations (monotone hull; PSA convention); prime implicants later |
| CCF time dependence | **rate scaling** by default |
| Work order | engine and editor in parallel from early on |
| GPL code | read for ideas, never port; Aralia models may be committed (CC-BY-SA note) |
| XFTA | final reports only |
| x86 venue | provided by the user later; until then Apple-M1/arm64 Docker |
| Determinism | **bit-identical across platforms**: vendored correctly-rounded libm (CORE-MATH, MIT) |

---

## 2. Architecture

```
web editor (TypeScript/React) ──► engine in WebAssembly (Web Worker)
fta CLI (C++) ──┐   Python package ──┐
                ▼                    ▼
        C API  fta.h  (handles + JSON in/out + array evaluation)
        ─────────────────────────────────────────────────────────
        model   : Risk-MEF JSON, Open-PSA XML and Galileo readers; expressions; CCF; validation
        pdag    : normalize, simplify, modules, variable order
        bdd     : BDD package → frozen circuit (flat arrays)
        quant   : probability, importance, curves, MTTF, frequency, uncertainty (all via sweeps)
        mcs     : minimal cut sets (ZBDD from BDD, cutoff)
        mc      : simple bit-parallel Monte Carlo (test oracle and cross-check)
        analysis: orchestration, budgets, report
```

### Compile once, query many

The expensive step (preprocessing and BDD) depends only on the structure (gates, house events, CCF
groups). Everything else is a cheap linear sweep over the frozen BDD. Editing a probability in the
editor, curves, uncertainty and importance therefore never rebuild the BDD.

---

## 3. Model layer

- **Readers.** Risk-MEF JSON (native), Open-PSA MEF XML, Galileo.
  - Readers are iterative, with depth caps, and handle UTF-16 input.
  - Duplicate JSON keys are rejected.
- **Validation** collects all problems with a location: undefined names, cycles, arity, `k` range, CCF rules.
- **Expressions.**
  - Parsed once into an AST and compiled to a small bytecode.
  - Evaluated over many **lanes** at once: time points or uncertainty samples.
  - Each parameter's distribution is sampled once per sample (state-of-knowledge correlation).
  - A basic event yields a pair (p, q = 1 − p) computed without cancellation (`p = −expm1(−λt)`, `q = exp(−λt)`).
- **CCF expansion** (verified in R2/R3). For a specific k-subset of members:

  | Model | Q_k |
  |---|---|
  | beta-factor | Q₁ = (1−β)Q, Q_m = βQ |
  | MGL | ω₁⋯ω_k(1−ω_{k+1})Q / C(m−1,k−1), with ω₁ = 1 and the last factor omitted at k = m |
  | alpha-factor | k/C(m−1,k−1)·α_k/α_t·Q, α_t = Σkα_k (staggered testing: α_k·Q/C(m−1,k−1)) |
  | phi-factor | φ_k·Q (Σφ = 1 required) |

  - **Rate scaling** (the default): q_k(t) = 1 − exp(−f_k λ t), where f_k = Q_k/Q.
  - Each member becomes an OR of its independent and common-cause events.
  - **Member-level importance** is computed by conditioning on the member:
    - FV = 1 − P(S | member's events all 0)/P;
    - RAW = P(S ∧ A)/(P(A)·P), where A = OR of the member's events, computed sign-free.

---

## 4. PDAG and preprocessing

- **Nodes:** constant, variable, AND, OR, ATLEAST(k), XOR. Negation is an edge sign.
  - Gates are hash-consed (identical gates are merged automatically).
  - ATLEAST arguments are a multiset.
  - All algorithms are iterative.
- **Passes** (each can be switched off for ablation):

  | Pass | When |
  |---|---|
  | P1 normalize (NAND/NOR/NOT/IFF/NULL → signs) | first version |
  | P2 house-event propagation | first version |
  | P3 merge identical gates | first version |
  | P4 coalesce (OR into OR, AND into AND, single parent) | first version |
  | P5 module detection (Dutuit–Rauzy, linear time) | first version |
  | P6 new modules from independent argument groups (as in SCRAM: private arguments, then groups of overlapping visit ranges) | Phase 2 |
  | P7 merge common arguments (as in SCRAM: gates of one kind sharing ≥ 2 arguments get one new shared gate for them) | Phase 2D, after P9 |
  | P8 distributivity and absorption (as in SCRAM: AND(OR(a,b), OR(a,c)) → OR(a, AND(b,c)) and the dual; AND(a, OR(a,b)) → a; superset arguments dropped) | Phase 2D, after P7 |
  | P9 Boolean optimization (redundant shared events) | M2; Phase 2: always first, without P9 only if the BDD exceeds its budget |

  Sequence: P4, P9 (+ P4), P7, P8, P4, P6, P5. The variable orders are those of the graph before P7 (P7, P8 and P6 only
  regroup arguments); exception (Phase B6): a read-once AND/OR module (AND/OR gates only, no node with two parent
  occurrences in it) uses its own canonical depth-first order as `dfs`, which gives the minimum n + 1 nodes. SCRAM's "decomposition of common nodes" was implemented as a restriction of P9 and removed: after
  P9 it rewrote 8 gates on 1 of 150 trees (Phase 2D, docs/PROGRESS.md).

- **Variable order:** depth-first on the preprocessed graph after a canonical argument sort, so input naming never changes results. Variants: shared-first, weight-based (Bouissou) and FORCE. The best one is chosen by measurement.
  Implemented (`--var-order`): global `dfs`, `dfs-shared-first`, `force`, `topo` (SCRAM's topological
  order: gate arguments before variable arguments, more parents first); per module
  (core/src/pdag_order.cpp, sources cited there) `dfs-heavy`/`dfs-light` (weight-sorted DFS,
  Bouissou–Bruyère–Rauzy), `dwa` (Minato's dynamic weight assignment), `force-span` (multi-start
  hypergraph FORCE, best cone span), `sloan` (wavefront reduction), `level` (Malik, deepest first).
  `min-span` (per module): of the ten orders, the one with the smallest total cone span (no BDD built).
  From the Track B order study (Phase B6; `research/order_discovery.md` §5): `rsloan` (sloan reversed, rule D1)
  and `rsloan-span` (reversed Sloan from 6 bottom candidates, smallest total cone span, rule D4); options only.
  `auto` races the orders of `--portfolio` (default `dfs,dfs-shared-first,force`; Phase 2E candidate
  `dfs,sloan,dfs-shared-first,force,force-span` = policy `pu`, not the default); module-local entries are computed only when raced. Study:
  bench/orders (84 trees, round 2 = interleaved run); race policies: docs/PROGRESS.md Phase 2E
  (`FTA_RACE_POLICY`, `apply_race_policy`).

---

## 5. BDD package and frozen circuit

**BDD package.**
- Edges are 32-bit with a complement bit. Nodes are 16 bytes in a paged arena.
- Unique table: open addressing. Computed cache: lossy, with AND/OR via De Morgan and ITE for k-of-n and XOR.
- As in CUDD, AND does not use the cache for an operand pair that is referenced at most once each
  (`Node::aux` counts parent edges, and the roots at the last garbage collection). The rule changes
  only what is cached, never a result or the node allocation sequence. Level-A replay: docs/BDD_TRACES.md.
- Operations are iterative, and a node budget gives a clean `budget exceeded` result instead of a crash.
- Modules are built separately; each appears as one variable in its parent. Resetting the manager
  between modules (and race attempts) costs O(1) in the computed caches (a new epoch invalidates
  them) and a 4K-slot unique table, so thousands of small modules (P6) stay cheap.
- k-of-n: ITE scheme over the arguments, deepest first, computing only the counts that can still
  reach k (the band, O(k·(n−k+1)) ITEs).
- Order race (per module, deterministic): every portfolio order at 64K live nodes, then at 1M; the
  1M round runs the orders by decreasing 64K-round progress (gates built; ties: portfolio order), the
  first to finish wins; if none finishes, the order with the most gates in the 1M round (ties: the
  one run first, i.e. the better one of the 64K round) gets the full budget, and its build continues
  the kept 1M attempt (own engine, static order; no rebuild). Options (`FTA_RACE_POLICY`, off by
  default): skip an order identical to one already tried; own engine: a race attempt also fails after
  F x budget computed-cache lookups (`Bdd::set_work_limit`; the node budget alone does not bound the
  work: one sloan attempt at 1M live nodes took 66 s and 1.5e9 lookups); the full-budget build has no
  work limit. Phase 2F options (own engine, static order; docs/PROGRESS.md): `+sub` breaks equal gate
  counts by the AND/OR arguments already combined in the gate where the attempt stopped (often all
  orders stop at the module's last gate); `+e<M>x<n>` after the 1M round, the n best attempts (kept,
  each in its own manager) continue with M x 2^20 live nodes, first to finish wins, else the best one
  goes on; `+fb` if the chosen order exceeds the full budget, the other candidates of the last round
  follow (fresh builds) before compile() drops P9. Phase 2F candidate `pu+sub+e4x3+e16x2+fb` (not the
  default; results in docs/PROGRESS.md). Phase 2G: `+fba` (instead of `+fb`) the fallback covers every other
  raced order, in the ranking of the 1M round (gates, then the tie rules), identical orders skipped, each
  fresh build with the race's work limit (`+w<F>`: F x full budget lookups); it acts only where `+fb`
  acts. `stats.fallbackBuilds` (JSON, printed when > 0) counts these builds. Not in the default (U with
  `+fba` loses one OpenPRA tree at 60 s: the chosen order's failing full build alone takes longer).
  Phase 2H: `+cap<F>` bounds the commitment to one full build: where `+fb`/`+fba` act, every build of the
  candidate list (the chosen order's continuation, then the fallbacks) first runs with a work limit of F x the
  lookups of the chosen order's own race attempts; builds stopped by it are repeated afterwards, in the same
  order, without it (fallbacks keep the `+w<F>` limit). Every build `+fba` tries is still tried. Not in the
  default: successful full builds after the race need 2–3x the chosen order's race lookups, so `+cap1` delays
  them and loses a generated held-out tree (docs/PROGRESS.md Phase 2H).
- **Dynamic reordering (optional, off by default):** Rudell's sifting by adjacent level swaps.
  - A swap rewrites the nodes of the upper variable in place, so every edge keeps its function. The high child stays
    regular, so complement-edge canonicity holds.
  - The unique table is keyed by (variable, lo, hi), with tombstones for deletions.
  - While reordering, `Node::aux` holds exact reference counts, so the node stays 16 bytes.
  - It is deterministic: limits are node-visit budgets and a growth factor, never time.
  - CLI: `--reorder none|sift|sift-converge`, `--reorder-at N` (dynamic trigger, default 1M live nodes, only below the
    attempt's node budget), `--reorder-final N` (sift a finished module BDD of at least N nodes).
  - Evaluation (`bench/results/reorder-sift`, 44 hard + 40 random trees): no unsolved tree becomes solvable. It costs
    nothing where it does not fire and 4–6× where it fires. Final sifting makes circuits 0.7–0.8× as large for 1.4–1.8×
    compile time. Hence it stays off by default.

**Other BDD packages** (CUDD, Sylvan, OxiDD, BuDDy) can replace the own package in the module
builds for comparisons (`--bdd-engine`, docs/ENGINES.md); the default build uses only the own one.

**Freeze.** After construction, the BDD is copied into flat topologically ordered arrays
(`var[], lo[], hi[]`) with one or more roots. Several roots let the editor get every gate value in
one sweep. All quantities are linear sweeps over these arrays.

---

## 6. Quantification (verified mathematics)

**Probability.** Each node carries both P and Q = 1 − P; a complemented edge swaps them, so no
subtraction occurs and very small top probabilities (e.g. 1e-13) keep full precision:

```
P = p·P(hi) + q·P(lo)        Q = p·Q(hi) + q·Q(lo)
```

**Importance** for all basic events at once:
1. One backward pass with two non-negative adjoints gives T1 and T0 per variable.
2. The Birnbaum measure is B = T1 − T0, exact.
3. The conditional probabilities are:
   - P(S|x) = P + q·B
   - P(S|x̄) = P − p·B
4. If either of these would cancel (very high RRW or RAW, or a non-coherent tree), that one value is recomputed exactly in an extra vectorized pass with p_x fixed to 0 or 1.

Derived measures:

| Measure | Formula |
|---|---|
| Criticality / FV | p·B/P |
| Diagnostic importance (DIF) | p·P(S\|x)/P |
| RAW | P(S\|x)/P |
| RRW | P/P(S\|x̄) |
| FV (cut-set convention) | from the cut sets |

**Lanes.** One sweep evaluates W values per node at once: time points for curves, samples for
uncertainty, or the conditioned cases above. W adapts to a memory budget.

**Time-dependent quantities:**

| Quantity | Method | Valid for |
|---|---|---|
| Unavailability Q(t) | lanes over time | always |
| Unreliability F(t) | equals Q(t) | coherent, non-repairable |
| Failure frequency w(t) | Σ B·w_e (Vesely) | coherent (non-coherent: labelled lower bound) |
| PFH | W(0,T)/T | as for frequency |
| PFDavg | time average of Q | always (periodic test supported) |
| MTTF | ∞ if F(∞) < 1, else ∫R dt (adaptive quadrature in log-time, as lanes) | coherent, non-repairable |
| Uncertainty | lanes = samples: mean, sd, quantiles; importance distributions | always |

---

## 7. Minimal cut sets

- **Semantics.** The minimal sets of failed events that cause the top event, with all others working. For trees with NOT/XOR, negations are ignored (the monotone hull, the PSA convention).
- **Algorithm.** Rauzy's `minsol` from the BDD into a ZBDD: iterative, memoised, with a probability or order cutoff applied inside the recursion. The truncation is exact for the kept family.
- **Modules.** Module cut sets are substituted using the rule verified in R2 (decided by the module's value at all-false).
- **Outputs:**
  - count;
  - top-k by probability;
  - full list (streamed);
  - rare-event and MCUB estimates;
  - coverage = P(kept sets)/P exact.
- **When the BDD exceeds its budget**, v1 reports "cut sets unavailable" (labelled). A direct top-down ZBDD method is added only if benchmarks show it is needed.

---

## 8. Engines and fallback

- **v1:** BDD with the best static order.
- If the BDD budget is exceeded, the result is labelled `budget exceeded`. Optionally a Monte Carlo estimate (labelled `estimated`, with a confidence interval) is given when P is not tiny.
- **Review checkpoint after the first benchmark table** decides whether a second exact engine is added: an external model counter first (days of work), a native decision-DNNF compiler only if justified.

---

## 9. Interfaces

**C API `fta.h`:**
- session, model load (from a pointer and length), validation diagnostics;
- compile (roots) → handle; compiled handles can be serialized, so the browser can hand them between workers;
- evaluate on arrays of (p, q) lanes: the fast path for the future HCL platform;
- JSON query in and JSON report out;
- cancel, budgets.

Every entry point is `noexcept`, and the library runs single-threaded by default.

**CLI `fta`:**

```
vibefta analyze model.json [--top ID] [--task probability,gates,mcs,importance,curve,frequency,pfdavg,mttf,uncertainty]
                       [--mission T] [--curve 0:8760:100] [--cutoff 1e-12] [--max-order N]
                       [--samples N --seed S] [--var-order auto|dfs|...] [--disable-pass P4]
                       [--budget-mem 4G] [--timeout S] [--format json|text|csv|html] [-o out]
vibefta convert in.xml out.json      vibefta validate model.json      vibefta info model.json
```

**Python:** the same capabilities, numpy arrays for lanes, and the benchmark harness.

**Web editor** (developed in parallel):
- static site; the engine runs in a Web Worker (WebAssembly), so models never leave the browser;
- **automatic layout:**
  - a tidy-tree layout with IEC 61025 symbols;
  - shared gates drawn once, with transfer markers elsewhere;
  - repeated basic events drawn as linked copies;
  - collapsible subtrees, smooth incremental re-layout;
- keyboard-first editing and a spreadsheet table for basic events;
- inline validation; live probability under every gate;
- results panels: cut sets highlighted on the tree, importance, curves, uncertainty;
- teaching views: BDD drawing for small trees, exact vs approximations;
- example library (NUREG-0492, textbook trees, robotics);
- import and export: JSON, Open-PSA, Galileo, SVG/PNG, HTML report.

---

## 10. Determinism and numerics

- Bit-identical results across Mac, Linux and WebAssembly. This requires:
  - vendored correctly-rounded math (CORE-MATH: exp, expm1, log, log1p, pow);
  - `-ffp-contract=off`, no `-ffast-math`, no flush-to-zero;
  - fixed evaluation order.
- Underflow is detected and reported.

---

## 10b. Parallelism and GPU (requested by the user)

Every parallel path keeps results **identical for 1 or N threads**. Work is divided by structure,
never by timing.

| Where | How | Milestone |
|---|---|---|
| Module compilation | independent modules compiled concurrently, one BDD manager per thread; results assembled in module order | M2 |
| Variable-order portfolio | orders raced on separate threads; the winner is chosen by the deterministic progress rule, never by wall clock | M2 |
| Lane sweeps | curves, uncertainty samples and the extra importance passes split into lane tiles across threads | M3 |
| Monte Carlo cross-check | independent sample blocks per thread (counter-based RNG) | M3 |
| Benchmarks | 1-thread headline plus a separate N-thread column (GPMC and XFTA are single-threaded) | M1+ |

**GPU.**
- BDD construction (pointer-chasing, hash tables) is a poor fit for GPUs.
- The frozen circuits are flat arrays, which suit GPUs well. They serve uncertainty analysis with 10⁵–10⁶ samples, long curves and bit-parallel Monte Carlo (Earthperson et al. reached about 10⁹ samples/s on a GTX 1660).
- Plan: a GPU backend for the lane evaluator and Monte Carlo after M3:
  - CUDA/SYCL on the x86 server, if it has an NVIDIA GPU;
  - Metal for native macOS builds (Docker cannot use the M1 GPU).
- WebAssembly threads need COOP/COEP headers on the hosting site. The browser engine starts single-threaded.

## 11. Verification

1. **Independent oracle.** A Python exact-fraction brute force that works directly on the JSON model. It computes probability, cut sets and every importance measure *by definition*.
2. **Random differential tests.** At least 10,000 random trees with ≤ 16 events and all gate types, compared with the oracle at 1e-12. Every pass on and off; every variable order.
3. **Reference values:**
   - Aralia: published 6-digit values;
   - GPMC and Storm logs: 1e-9;
   - minimal cut set counts from the Aralia table;
   - at least 10 hand-computed examples.
4. **Stress tests:** a 100k-deep chain on a 256 KB stack, a 100k-wide gate, budget exhaustion, cancellation.
5. **Golden files carry their provenance.** Tolerances live in one file. Any change to either is flagged for human review.

---

## 12. Benchmarks

- **Tracks, never mixed:**
  - (a) exact probability from cold start;
  - (b) warm re-queries (curves, uncertainty, all importances);
  - (c) minimal cut sets with matched cutoffs.
- **Corpora:**
  - Aralia (43);
  - BDDs-Strike-Back (215);
  - Coyan (144);
  - FFORT static models;
  - OpenPRA synthetic models;
  - the robotics suite (23 literature models plus a generator).
- **Metrics:**
  - 1-thread headline;
  - solved counts at 60 s and 300 s;
  - median and p95 times; PAR-2; peak memory;
  - cactus plots; geometric-mean speed-up on commonly solved instances above 20 ms.
- **Competitors:** SCRAM, Storm-dft, Coyan/GPMC and PRAXIS on arm64 natively; XFTA only in the final report, on x86.
- The harness checks every output: a wrong answer counts as a failure.

---

## 13. Plan

| Step | Content | Done when |
|---|---|---|
| **M0** | repo baseline, Docker image, `scripts/check.sh`, Risk-MEF JSON / Open-PSA / Galileo readers, Python oracle + random tree generator, benchmark fetch script | all corpora load; the oracle matches hand examples |
| **M1** | PDAG P1–P5, BDD, freeze, probability and gate values, CLI, harness v0, **first benchmark table** | differential tests pass; Aralia matches; table vs SCRAM, Storm and GPMC |
| ⛳ | **Review with the user** (first table; is a second engine needed?) | |
| **M2** | importance, cut sets, CCF, P6–P9, C API | importance = oracle; Aralia #MCS match |
| **M3** | lanes: curves, frequency, PFDavg, MTTF, uncertainty; Python package | warm-track table |
| **E1** (from M0, in parallel) | editor: model store, auto-layout, symbols, editing, validation | layout of Aralia trees looks clean; keyboard editing works |
| **E2** (after M1) | editor + WASM engine: live results, panels, import/export, examples | end-to-end in the browser |
| **M4** | full benchmark report (+ XFTA on x86), validation report, manuals | reproducible with one command |
| **Later** | second exact engine (if needed), dynamic FTs, event trees, HCL | |

**Working rules** (for autonomous work):
- one feature per commit, the tree green;
- `docs/PROGRESS.md` kept up to date;
- deviations from this document are recorded in `docs/adr/`;
- independent oracles only;
- no silent changes to golden files or tolerances;
- test resource caps of 2 GB and 60 s;
- stop and ask at the ⛳ review points.
