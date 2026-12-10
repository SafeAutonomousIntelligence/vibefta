// fta — compiled (frozen) circuits and their evaluation.
//
// compile(): PDAG modules -> BDDs -> flat topologically ordered arrays ("circuits").
// evaluate(): one linear sweep per module computing (P, Q = 1-P) per node without subtraction,
// for W lanes at once.
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "vibefta/pdag.hpp"

namespace vibefta {

/// Frozen BDD of one module: nodes 1..N-1 in topological order (children first), node 0 = ONE.
struct Circuit {
  std::vector<uint32_t> var;     // input slot of each node
  std::vector<uint32_t> lo, hi;  // edges: (node << 1) | complement
  std::vector<uint32_t> outputs; // edges of the module's output functions
  size_t size() const { return var.size(); }
};

/// Where a value comes from.
struct ValueRef {
  enum Kind : uint8_t { Constant, Atom, Module } kind = Constant;
  uint32_t index = 0;   // atom index, or module index
  uint32_t output = 0;  // output number within the module
  bool negated = false;
  bool constant_true = false;
};

struct Compiled {
  struct Mod {
    Circuit circuit;
    std::vector<ValueRef> inputs;  // per input slot: atom or sub-module output 0
  };
  std::vector<Mod> modules;        // children before parents
  std::vector<ValueRef> roots;     // requested roots
  std::vector<ValueRef> gates;     // per model gate (observable gates only; others Constant + flag)
  std::vector<uint8_t> gate_known; // 1 if gates[i] is meaningful
  bool coherent = true;
  struct Stats {
    size_t pdag_gates_input = 0, pdag_gates = 0, pdag_vars = 0, modules = 0;
    size_t bdd_peak_nodes = 0, circuit_nodes = 0;
    size_t reorderings = 0, reorder_swaps = 0;  // dynamic variable reordering (sifting) calls
    double pdag_ms = 0;
    size_t p9_rewrites = 0, p9_work = 0, p9_size = 0;  // Boolean optimization of the used attempt (diagnostics)
    size_t p7_merges = 0, p8_rewrites = 0;  // P7 new gates, P8 rewritten gates (diagnostics)
    // BDD engine (--bdd-engine) and timing of the module BDD builds (diagnostics only: time never
    // influences a decision). bdd_ms: all module builds including the order-portfolio race and the
    // freeze; freeze_ms: copying the final BDDs into circuits (part of bdd_ms).
    std::string engine = "own", engine_version;
    double bdd_ms = 0, freeze_ms = 0;
    std::vector<double> module_ms;      // per module: BDD build incl. race and freeze (ms)
    std::vector<uint32_t> module_order; // per module: index of the chosen portfolio order
    // Overhead split (diagnostics, docs/ENGINES.md): race_ms = discarded order-race attempts (part
    // of bdd_ms); retry_ms = failed attempts of the preprocessing portfolio of compile() (whole
    // compile_with runs, not part of bdd_ms). *_call_ms = time inside BddEngine calls (external
    // engines, builds with VIBEFTA_ENGINE_CALL_TIMING only; engine_call_ms < 0 otherwise), in total
    // and within the discarded race and retry attempts; engine_reset_ms = the part of
    // engine_call_ms spent creating and resetting managers.
    double race_ms = 0, retry_ms = 0;
    // Finer clocks of the attempt that was used (diagnostics only): order_ms = computing the static
    // variable orders (global ones in the PDAG, module-local ones on first use); build_ms = the
    // module builds whose result is used (a race attempt that finished, or the full-budget build),
    // incl. freeze. With several threads these are sums over threads (CPU time).
    double order_ms = 0, build_ms = 0;
    // Deterministic work counters of the own BDD package (0 for other engines): nodes created in
    // all module builds (incl. discarded race attempts), in the discarded race attempts alone, and
    // computed-cache lookups (AND + ITE).
    uint64_t bdd_created = 0, race_created = 0, cache_lookups = 0;
    // Full-budget builds after the chosen order of a module exceeded the full budget (race fallback,
    // FTA_RACE_POLICY suffixes +fb / +fba), over all preprocessing attempts (diagnostics; 0 by default).
    size_t fallback_builds = 0;
    double engine_call_ms = -1, race_call_ms = 0, retry_call_ms = 0, engine_reset_ms = 0;
  } stats;
};

struct CompileOptions {
  PdagOptions pdag;
  size_t node_budget = 50'000'000;  // per module (per thread)
  unsigned threads = 1;             // modules compiled in parallel (results identical for any value)
  bool auto_preprocess = true;      // preprocessing portfolio of compile(): P9, then without P9 on failure
  // Dynamic variable reordering (Rudell's sifting; off by default). All limits are node counts.
  enum class Reorder : uint8_t { None, Sift, SiftConverge } reorder = Reorder::None;
  size_t reorder_at = size_t(1) << 20;  // sift when a module's live BDD reaches this size (then at
                                        // 2x the size after sifting); also once more when the node
                                        // budget is hit in the final build (then the gate is retried).
                                        // 0 = never during the build
  size_t reorder_final_at = 0;          // sift a module's final BDD before freezing it when it has at
                                        // least this many nodes (smaller circuit); 0 = never
  double reorder_work = 50;             // sifting work budget per call: node visits per live node
  // BDD engine for the module builds (docs/ENGINES.md): "own" (default, VibeFTA's package used
  // directly) or an external library compiled into this build (bdd_engine_names()). External
  // engines compile modules sequentially; bdd_engine_threads are the library's own workers.
  std::string bdd_engine = "own";
  unsigned bdd_engine_threads = 1;
  // BDD operation trace (docs/BDD_TRACES.md): non-empty = after a successful compile, write the
  // gate-level operation sequence of every module's final build (with its chosen order) to this
  // file. analyze() appends the atom probabilities and the reference values. Off by default; it
  // re-runs the module builds once on "own-iface" and does not change any result.
  std::string record_trace;
  // Variable-order race policy (docs/PROGRESS.md Phase 2E-2H). The defaults with the default portfolio
  // are policy "u" (= pf:rsloan-span,dfs,sloan,dfs-shared-first,force,force-span+w8+sub+e4x3+e16x2+fb,
  // configuration U of the final benchmark; the default since 2026-12); the earlier default is "p0"
  // (the Phase 2C race). apply_race_policy() sets them by name (CLI --race-policy; the environment
  // variable FTA_RACE_POLICY, read by compile(), overrides both).
  int race_smallest_rounds = 0;   // race rounds < this: build every order, keep the smallest finished BDD
  bool race_tree_direct = false;  // modules that are trees (no input or gate with two parents inside
                                  // the module): portfolio entry 0 alone, no race; entry 0 is not
                                  // raced on the other modules
  int race_small_direct = -1;     // >= 0: other modules with <= race_small_inputs inputs use this
                                  // portfolio entry alone, no race
  size_t race_small_inputs = 16;
  size_t race_end = SIZE_MAX;     // portfolio entries >= this are never raced (used alone only)
  bool race_dedupe = true;        // an order identical to one already tried in the round is skipped
  bool race_tie_cost = false;     // attempts with equal progress (gates built): fewer nodes created up
                                  // to the last completed gate first (own engine), then run order
  uint64_t race_work_factor = 8;  // > 0: a race attempt also fails after factor x budget computed-cache
                                  // lookups (own engine; the full-budget build has no work limit)
  // Phase 2F (docs/PROGRESS.md; race_sub, race_escalate and race_fallback are on in "u", off in "p0"):
  bool race_sub = true;           // equal gates built: more arguments combined in the AND/OR gate where
                                  // the attempt stopped first
  std::vector<std::pair<size_t, size_t>> race_escalate{{size_t(4) << 20, 3}, {size_t(16) << 20, 2}};
                                  // after the 1M round: rounds (budget, n) that
                                  // continue the kept attempts of the n best candidates of the previous
                                  // round with the larger budget, first fit (own engine, static order)
  bool race_fallback = true;      // the chosen order exceeds the full budget: the other candidates of
                                  // the last round, best first, before compile() drops P9
  bool race_fallback_all = false; // with race_fallback (Phase 2G, suffix +fba): instead every other raced
                                  // order, ranked as in the 1M round; each attempt with race_work_factor
                                  // x node_budget cache lookups (if race_work_factor > 0)
  uint64_t race_cap = 0;          // Phase 2H (suffix +cap<F>): > 0: every full-budget build after a race
                                  // with no finished attempt (the chosen order's and the fallbacks') first
                                  // runs with a work limit of F x the chosen order's race lookups; builds
                                  // stopped by it are repeated afterwards without it (own engine)
  size_t race_budgets[2] = {size_t(1) << 16, size_t(1) << 20};  // live nodes of the two fresh race
                                  // rounds (tests use smaller ones)
};

/// Sets the variable-order portfolio and the race fields of `o` to a named policy (docs/PROGRESS.md
/// Phase 2E; CLI --race-policy, also read from the environment variable FTA_RACE_POLICY by compile()):
///   u   the default: pf:rsloan-span,dfs,sloan,dfs-shared-first,force,force-span+w8+sub+e4x3+e16x2+fb
///       (configuration U of the final benchmark, 2026-11)
///   p0  the earlier default (until 2026-12; V2 of the final benchmark), the Phase 2C race: dfs,
///       dfs-shared-first, force; the first order that fits 64K, then 1M
///   p1  portfolio sloan, force-span, topo, first fit
///   p2  sloan, force-span, topo: the smallest finished BDD of the 64K round, else first fit at 1M
///   p3  sloan and min-span, as p2
///   p4-1, p4-2, p4-3  p1..p3, with tree modules built with dfs alone (no race)
///   pf:<order>,<order>,...  the given portfolio, first fit
///   pu  pf:dfs,sloan,dfs-shared-first,force,force-span+w8 (Phase 2E candidate; not the default:
///       lost 4 of 193 solved test trees, see docs/PROGRESS.md)
///   pu+sub+e4x3+e16x2+fb  Phase 2F candidate (loses 2 OpenPRA trees, see docs/PROGRESS.md; "u" adds
///       rsloan-span as the first order)
/// Suffixes: "+s2" the smallest rule also at 1M; "+topo16" modules with <= 16 inputs that are not
/// trees use topo alone; "+w<F>" race attempts also fail after F x budget cache lookups; "+tc"
/// equal progress is broken by the nodes created up to the last completed gate; Phase 2F: "+sub" equal
/// progress is broken by the AND/OR arguments combined in the gate where the attempt stopped;
/// "+e<M>x<n>" (repeatable, e.g. +e4x2+e16x1) after the 1M round, the n best attempts continue with
/// M x 2^20 live nodes, first fit; "+fb" the next candidates when the chosen order exceeds the full
/// budget; Phase 2G: "+fba" (instead of +fb) every other raced order in the ranking of the 1M round
/// (gates, then the tie rules), each with the work limit of "+w<F>" (F x full budget lookups).
/// Policies other than p0 skip an order identical to one already tried.
/// Throws Error for an unknown name.
void apply_race_policy(const std::string& policy, CompileOptions& o);

/// Compiles the model for the given roots. Throws BudgetExceeded when the BDD budget is exceeded.
Compiled compile(const Model& m, const Instance& in, const std::vector<std::string>& roots, const CompileOptions& opt);

/// Values (P, Q) of every root and observable gate for W lanes, from atom (p, q) arrays
/// (atom-major, p[a*W + l]).
struct Values {
  int W = 1;
  std::vector<double> rootP, rootQ;  // root r, lane l: [r*W + l]
  std::vector<double> gateP, gateQ;  // model gate g, lane l: [g*W + l] (NaN if unknown)
};
Values evaluate(const Compiled& c, const std::vector<double>& p, const std::vector<double>& q, int W);

/// Lanes per evaluate() call such that the working arrays (largest module circuit x W x 16 bytes)
/// stay within `bytes`; between 1 and `max_lanes` (DESIGN §6: W adapts to a memory budget).
int lanes_for(const Compiled& c, int max_lanes, size_t bytes = size_t(256) << 20);

/// Sign-free adjoints of root `root` (one lane): T1[a] = dP/dp_a, T0[a] = dP/dq_a with p and q
/// treated as independent inputs. Birnbaum = T1 - T0 (exact); P(S|x) = P + q*B; P(S|not x) = P - p*B.
struct Adjoints {
  double P = 0, Q = 1;
  std::vector<double> T1, T0;  // per atom
};
Adjoints adjoints(const Compiled& c, const std::vector<double>& p, const std::vector<double>& q, size_t root);

}  // namespace vibefta
