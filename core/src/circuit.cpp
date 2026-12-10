#include "vibefta/circuit.hpp"

#include <algorithm>
#include <cmath>
#include <limits>
#include <memory>
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <chrono>
#include <mutex>
#include <string>
#include <thread>
#include <type_traits>
#include <unordered_map>

#include "vibefta/bdd.hpp"
#include "vibefta/bdd_engine.hpp"
#ifdef VIBEFTA_HAVE_CUDD
#include "cudd.h"
#endif

namespace vibefta {

namespace {

/// Copies the nodes reachable from `outs` into a circuit (iterative post-order).
Circuit freeze(const Bdd& bdd, const std::vector<Bdd::Edge>& outs) {
  Circuit c;
  std::unordered_map<uint32_t, uint32_t> id;  // bdd node -> circuit node
  id.reserve(1024);
  id[0] = 0;
  c.var.push_back(0);
  c.lo.push_back(0);
  c.hi.push_back(0);
  std::vector<std::pair<uint32_t, uint8_t>> st;
  for (Bdd::Edge e : outs) {
    uint32_t r = e >> 1;
    if (id.count(r)) continue;
    st.push_back({r, 0});
    while (!st.empty()) {
      auto& [u, stage] = st.back();
      if (id.count(u)) {
        st.pop_back();
        continue;
      }
      const Bdd::Node& n = bdd.node(u);
      uint32_t lo = n.lo >> 1, hi = n.hi >> 1;
      // visit the larger-index child first (heuristic for a smaller live frontier)
      if (stage == 0) {
        stage = 1;
        if (!id.count(hi)) {
          st.push_back({hi, 0});
          continue;
        }
      }
      if (stage == 1) {
        stage = 2;
        if (!id.count(lo)) {
          st.push_back({lo, 0});
          continue;
        }
      }
      uint32_t nid = (uint32_t)c.var.size();
      c.var.push_back(n.level);
      c.lo.push_back((id[lo] << 1) | (n.lo & 1u));
      c.hi.push_back((id[hi] << 1) | (n.hi & 1u));
      id[u] = nid;
      st.pop_back();
    }
  }
  for (Bdd::Edge e : outs) c.outputs.push_back((id[e >> 1] << 1) | (e & 1u));
  return c;
}

}  // namespace

namespace {

struct ReorderLog {
  size_t sifts = 0, swaps = 0;
};

Bdd::SiftOptions sift_options(const CompileOptions& opt, size_t live) {
  Bdd::SiftOptions so;
  so.converge = opt.reorder == CompileOptions::Reorder::SiftConverge;
  so.max_work = (size_t)(opt.reorder_work * (double)live) + ((size_t)1 << 18);
  return so;
}

// ---- BDD operations used by build_module (docs/ENGINES.md)
//
// OwnOps: VibeFTA's package used directly (the default; inlined, no reference counting: garbage is
// collected from the live values between gates). EngineOps: any BddEngine (owned handles,
// released explicitly). Both run exactly the same build algorithm.

struct OwnOps {
  using Ref = Bdd::Edge;
  static constexpr bool kOwn = true;
  Bdd& bdd;
  void reset(uint32_t /*num_vars*/, size_t budget) {
    bdd.set_budget(budget);
    bdd.reset();
  }
  Ref var(uint32_t v) { return bdd.var(v); }
  Ref constant(bool v) const { return v ? Bdd::ONE : Bdd::ZERO; }
  Ref literal(Ref f, bool neg) const { return f ^ (neg ? 1u : 0u); }
  void release(Ref) const {}
  Ref And(Ref f, Ref g) { return bdd.And(f, g); }
  Ref Or(Ref f, Ref g) { return bdd.Or(f, g); }
  Ref Xor(Ref f, Ref g) { return bdd.Xor(f, g); }
  Ref AtLeast(uint32_t k, const std::vector<Ref>& args) { return bdd.AtLeast(k, args); }
  uint32_t level(Ref f) const { return bdd.level(f); }
  size_t peak() const { return bdd.peak_nodes(); }
};

/// ATLEAST(k) by ITE with exactly the scheme of Bdd::AtLeast: deepest arguments first,
/// cur[j] = "at least j of the rest" (shared by EngineOps and TraceOps).
template <class Ops>
typename Ops::Ref atleast_by_ite(Ops& ops, uint32_t k, std::vector<typename Ops::Ref> args) {
  using Ref = typename Ops::Ref;
  const size_t n = args.size();
  if (k == 0) return ops.constant(true);
  if (k > n) return ops.constant(false);
  std::stable_sort(args.begin(), args.end(), [&](Ref a, Ref b) { return ops.level(a) < ops.level(b); });
  std::vector<Ref> cur(k + 1), nxt(k + 1);
  cur[0] = ops.constant(true);
  for (uint32_t j = 1; j <= k; ++j) cur[j] = ops.constant(false);
  for (size_t ii = n; ii-- > 0;) {
    nxt[0] = ops.constant(true);
    const size_t remaining = n - ii;
    const uint32_t lo = k > ii + 1 ? (uint32_t)(k - ii) : 1u;  // the band, as in Bdd::AtLeast
    for (uint32_t j = 1; j < lo; ++j) nxt[j] = ops.constant(false);  // never read
    for (uint32_t j = lo; j <= k; ++j)
      nxt[j] = j > remaining ? ops.constant(false) : ops.Ite(args[ii], cur[j - 1], cur[j]);
    for (Ref r : cur) ops.release(r);
    std::swap(cur, nxt);
  }
  for (uint32_t j = 0; j < k; ++j) ops.release(cur[j]);
  return cur[k];
}

template <class E>
Circuit freeze_engine(E& e, const std::vector<typename E::Ref>& outs);

// Time spent inside BddEngine calls of EngineOps (adapter-overhead study, docs/ENGINES.md). Only
// in builds with -DVIBEFTA_ENGINE_CALL_TIMING (default builds: no clock). External engines compile
// modules sequentially, so one accumulator suffices.
double g_engine_call_ms = 0, g_engine_reset_ms = 0;
#ifdef VIBEFTA_ENGINE_CALL_TIMING
struct CallClock {
  std::chrono::steady_clock::time_point t0 = std::chrono::steady_clock::now();
  ~CallClock() {
    g_engine_call_ms += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
  }
};
#define VIBEFTA_CALL(expr) \
  do {                     \
    CallClock vb_clock_;   \
    return expr;           \
  } while (0)
#else
#define VIBEFTA_CALL(expr) return expr
#endif

struct EngineOps {
  using Ref = BddEngine::Ref;
  static constexpr bool kOwn = false;
  BddEngine& e;
  void reset(uint32_t num_vars, size_t budget) {
#ifdef VIBEFTA_ENGINE_CALL_TIMING
    const double before = g_engine_call_ms;
    {
      CallClock c;
      e.reset(num_vars, budget);
    }
    g_engine_reset_ms += g_engine_call_ms - before;  // manager (re)initialisation: part of the calls
#else
    e.reset(num_vars, budget);
#endif
  }
  Ref var(uint32_t v) { VIBEFTA_CALL(e.var(v)); }
  Ref constant(bool v) { VIBEFTA_CALL(e.constant(v)); }
  Ref literal(Ref f, bool neg) { VIBEFTA_CALL(neg ? e.Not(f) : e.copy(f)); }
  void release(Ref f) { VIBEFTA_CALL(e.release(f)); }
  Ref And(Ref f, Ref g) { VIBEFTA_CALL(e.And(f, g)); }
  Ref Or(Ref f, Ref g) { VIBEFTA_CALL(e.Or(f, g)); }
  Ref Xor(Ref f, Ref g) { VIBEFTA_CALL(e.Xor(f, g)); }
  Ref Ite(Ref f, Ref g, Ref h) { VIBEFTA_CALL(e.Ite(f, g, h)); }
  Ref AtLeast(uint32_t k, std::vector<Ref> args) { return atleast_by_ite(*this, k, std::move(args)); }
  uint32_t level(Ref f) { VIBEFTA_CALL(e.top_level(f)); }
  size_t peak() { return e.peak_nodes(); }
  /// The module's final BDDs as a circuit (the caller releases its handles afterwards).
  Circuit finish(const std::vector<Ref>& outs) { return freeze_engine(e, outs); }
};

/// Records the operation sequence of the module builds (docs/BDD_TRACES.md) while executing it on
/// an engine ("own-iface"). Handles are SSA ids (one per operation result, dense, in execution
/// order); a copy of a handle is the same id with one more reference, and `free <id>` is written
/// when the last reference is released. Module outputs keep one extra reference (never freed in
/// the trace: the replay needs them for the probability).
struct TraceOps {
  using Ref = uint32_t;
  static constexpr bool kOwn = false;
  BddEngine& e;
  std::string& out;                // text buffer, written to `file` in blocks of 1 MB
  std::FILE* file;
  std::vector<BddEngine::Ref> fn;  // id -> engine handle
  std::vector<uint32_t> rc;        // id -> references held by the build
  char buf[96];
  void reset(uint32_t, size_t) {}  // one manager for all modules (no reset between modules)
  Ref add(BddEngine::Ref f) {
    fn.push_back(f);
    rc.push_back(1);
    return (Ref)(fn.size() - 1);
  }
  void line(int n) {
    out.append(buf, (size_t)n);
    if (out.size() >= (1u << 20)) flush();
  }
  void flush() {
    std::fwrite(out.data(), 1, out.size(), file);
    out.clear();
  }
  Ref var(uint32_t v) {
    Ref r = add(e.var(v));
    line(std::snprintf(buf, sizeof buf, "var %u %u\n", r, v));
    return r;
  }
  Ref constant(bool v) {
    Ref r = add(e.constant(v));
    line(std::snprintf(buf, sizeof buf, "const %u %d\n", r, v ? 1 : 0));
    return r;
  }
  Ref literal(Ref f, bool neg) {
    if (!neg) {
      ++rc[f];
      return f;
    }
    Ref r = add(e.Not(fn[f]));
    line(std::snprintf(buf, sizeof buf, "not %u %u\n", r, f));
    return r;
  }
  void release(Ref f) {
    if (--rc[f]) return;
    e.release(fn[f]);
    line(std::snprintf(buf, sizeof buf, "free %u\n", f));
  }
  Ref bin(const char* op, BddEngine::Ref x, Ref f, Ref g) {
    Ref r = add(x);
    line(std::snprintf(buf, sizeof buf, "%s %u %u %u\n", op, r, f, g));
    return r;
  }
  Ref And(Ref f, Ref g) { return bin("and", e.And(fn[f], fn[g]), f, g); }
  Ref Or(Ref f, Ref g) { return bin("or", e.Or(fn[f], fn[g]), f, g); }
  Ref Xor(Ref f, Ref g) { return bin("xor", e.Xor(fn[f], fn[g]), f, g); }
  Ref Ite(Ref f, Ref g, Ref h) {
    Ref r = add(e.Ite(fn[f], fn[g], fn[h]));
    line(std::snprintf(buf, sizeof buf, "ite %u %u %u %u\n", r, f, g, h));
    return r;
  }
  Ref AtLeast(uint32_t k, std::vector<Ref> args) { return atleast_by_ite(*this, k, std::move(args)); }
  uint32_t level(Ref f) { return e.top_level(fn[f]); }
  size_t peak() { return e.peak_nodes(); }
  Circuit finish(const std::vector<Ref>& outs) {
    std::vector<BddEngine::Ref> fs;
    for (size_t k = 0; k < outs.size(); ++k) {
      ++rc[outs[k]];
      fs.push_back(fn[outs[k]]);
      line(std::snprintf(buf, sizeof buf, "output %zu %u\n", k, outs[k]));
    }
    return freeze_engine(e, fs);
  }
};

#ifdef VIBEFTA_HAVE_CUDD
/// "cudd-direct" (research option, docs/ENGINES.md): CUDD called directly like OwnOps, without the
/// BddEngine interface. One manager for all modules (no reset); only the final build of each module
/// runs on CUDD, the order race runs on the own package. Budget: Cudd_SetMaxLive.
struct CuddOps {
  using Ref = DdNode*;
  static constexpr bool kOwn = false;
  DdManager* dd;
  size_t budget;
  explicit CuddOps(size_t node_budget) : budget(node_budget) {
    dd = Cudd_Init(0, 0, CUDD_UNIQUE_SLOTS, CUDD_CACHE_SLOTS, 0);
    if (!dd) throw BudgetExceeded("CUDD: Cudd_Init failed");
    Cudd_AutodynDisable(dd);
    Cudd_SetMaxLive(dd, (unsigned)std::min<size_t>(node_budget, 0xFFFFFFFFu));
  }
  ~CuddOps() { Cudd_Quit(dd); }
  CuddOps(const CuddOps&) = delete;
  CuddOps& operator=(const CuddOps&) = delete;
  [[noreturn]] void fail() {
    Cudd_ErrorType err = Cudd_ReadErrorCode(dd);
    Cudd_ClearErrorCode(dd);
    throw BudgetExceeded(err == CUDD_TOO_MANY_NODES ? "CUDD live-node budget of " + std::to_string(budget) + " nodes exceeded"
                                                    : std::string("CUDD out of memory"));
  }
  Ref own(DdNode* r) {
    if (!r) fail();
    Cudd_Ref(r);
    return r;
  }
  void reset(uint32_t, size_t) {}
  Ref var(uint32_t v) { return own(Cudd_bddIthVar(dd, (int)v)); }
  Ref constant(bool v) { return own(v ? Cudd_ReadOne(dd) : Cudd_Not(Cudd_ReadOne(dd))); }
  Ref literal(Ref f, bool neg) { return own(neg ? Cudd_Not(f) : f); }
  void release(Ref f) { Cudd_RecursiveDeref(dd, f); }
  Ref And(Ref f, Ref g) { return own(Cudd_bddAnd(dd, f, g)); }
  Ref Or(Ref f, Ref g) { return own(Cudd_bddOr(dd, f, g)); }
  Ref Xor(Ref f, Ref g) { return own(Cudd_bddXor(dd, f, g)); }
  Ref Ite(Ref f, Ref g, Ref h) { return own(Cudd_bddIte(dd, f, g, h)); }
  Ref AtLeast(uint32_t k, std::vector<Ref> args) { return atleast_by_ite(*this, k, std::move(args)); }
  uint32_t level(Ref f) { return top_level(f); }
  size_t peak() { return (size_t)Cudd_ReadPeakNodeCount(dd); }
  // graph access (freeze)
  uint32_t top_level(Ref f) {
    DdNode* r = Cudd_Regular(f);
    return Cudd_IsConstant(r) ? BddEngine::kTerminalLevel : (uint32_t)Cudd_ReadPerm(dd, (int)Cudd_NodeReadIndex(r));
  }
  int terminal(Ref f) {
    if (!Cudd_IsConstant(Cudd_Regular(f))) return -1;
    return f == Cudd_ReadOne(dd) ? 1 : 0;
  }
  void cofactors(Ref f, Ref* f0, Ref* f1) {
    DdNode* r = Cudd_Regular(f);
    *f1 = Cudd_NotCond(Cudd_T(r), Cudd_IsComplement(f));
    *f0 = Cudd_NotCond(Cudd_E(r), Cudd_IsComplement(f));
  }
  Circuit finish(const std::vector<Ref>& outs) { return freeze_engine(*this, outs); }
};
#endif

/// Copies the functions `outs` of an engine into a circuit in VibeFTA's canonical form (complement
/// edges, regular high edge), whatever the library's own convention (complement edges with another
/// normal form, or none). The circuit is therefore the same node set for every engine. E: a
/// BddEngine, or a direct operation set with the same terminal / top_level / cofactors.
template <class E>
Circuit freeze_engine(E& e, const std::vector<typename E::Ref>& outs) {
  using Ref = typename E::Ref;
  Circuit c;
  c.var.push_back(0);
  c.lo.push_back(0);
  c.hi.push_back(0);
  struct Key {
    uint32_t v, lo, hi;
    bool operator==(const Key& o) const { return v == o.v && lo == o.lo && hi == o.hi; }
  };
  struct KeyHash {
    size_t operator()(const Key& k) const {
      uint64_t x = ((uint64_t)k.lo << 32 | k.hi) ^ ((uint64_t)k.v * 0x9E3779B97F4A7C15ULL);
      x ^= x >> 33;
      x *= 0xff51afd7ed558ccdULL;
      return (size_t)(x ^ (x >> 33));
    }
  };
  std::unordered_map<Key, uint32_t, KeyHash> uniq;
  std::unordered_map<Ref, uint32_t> edge;  // engine function -> circuit edge
  edge.reserve(1024);
  struct Fr {
    Ref f, f0, f1;
    uint8_t stage;
  };
  std::vector<Fr> st;
  auto visit = [&](Ref root) {
    if (edge.count(root)) return;
    st.push_back({root, 0, 0, 0});
    while (!st.empty()) {
      Fr& fr = st.back();
      if (fr.stage == 0) {
        if (edge.count(fr.f)) {
          st.pop_back();
          continue;
        }
        int t = e.terminal(fr.f);
        if (t >= 0) {
          edge[fr.f] = t ? 0u : 1u;  // ONE = node 0, ZERO = complemented ONE
          st.pop_back();
          continue;
        }
        e.cofactors(fr.f, &fr.f0, &fr.f1);
        fr.stage = 1;
        if (!edge.count(fr.f1)) {  // high child first, as in freeze()
          Ref h = fr.f1;
          st.push_back({h, 0, 0, 0});
          continue;
        }
      }
      if (fr.stage == 1) {
        fr.stage = 2;
        if (!edge.count(fr.f0)) {
          Ref l = fr.f0;
          st.push_back({l, 0, 0, 0});
          continue;
        }
      }
      uint32_t lo = edge.at(fr.f0), hi = edge.at(fr.f1);
      uint32_t neg = 0, r;
      if (lo == hi) {
        r = lo;  // not reduced (does not happen for a canonical BDD)
      } else {
        if (hi & 1u) {
          hi ^= 1u;
          lo ^= 1u;
          neg = 1;
        }
        const uint32_t lvl = e.top_level(fr.f);
        auto [it, inserted] = uniq.try_emplace(Key{lvl, lo, hi}, (uint32_t)c.var.size());
        if (inserted) {
          c.var.push_back(lvl);
          c.lo.push_back(lo);
          c.hi.push_back(hi);
        }
        r = (it->second << 1) | neg;
      }
      edge[fr.f] = r;
      st.pop_back();
    }
  };
  for (Ref f : outs) visit(f);
  for (Ref f : outs) c.outputs.push_back(edge.at(f));
  return c;
}

/// Builds and freezes the BDD of one module with the given variable order (input slot s of `order`
/// is BDD variable s). Throws BudgetExceeded. With dynamic reordering (own engine only) the final
/// order may differ: `level_vars` receives the input slot at each level, and circuit variables are
/// levels. `freeze_ms` accumulates the time spent freezing (diagnostics only).
///
/// Resumable: after a BudgetExceeded the build state stays consistent (the gate that hit the budget
/// is redone from its arguments), so with the own engine a race attempt can be continued with a
/// larger budget instead of being rebuilt from scratch (race_orders). The gates are always built in
/// the same sequence, so the final BDD is the same canonical one either way.
template <class Ops>
struct ModuleBuild {
  using Ref = typename Ops::Ref;
  Ops& ops;
  const Pdag& pdag;
  const Pdag::Module& mod;
  const CompileOptions& opt;
  ReorderLog* log;
  std::unordered_map<uint32_t, Ref> value;    // pdag node -> BDD (owned)
  std::unordered_map<uint32_t, uint32_t> uses;  // remaining consumers (intermediate BDDs are dropped)
  size_t next_gate = 0;                       // gates mod.gates[0, next_gate) are built
  const bool reorder, dynamic;
  size_t next_sift, next_gc = 0;
  std::vector<Ref> live, args;
  uint64_t created_done = 0;  // own engine: manager's created counter after the last completed gate
  size_t sub_done = 0;        // AND/OR gate being built: arguments already combined (race progress
                              // within a gate; 0 for other gate kinds)

  ModuleBuild(Ops& o, const Pdag& p, const Pdag::Module& m, const std::vector<uint32_t>& order,
              const CompileOptions& op, ReorderLog* lg)
      : ops(o), pdag(p), mod(m), opt(op), log(lg),
        reorder(Ops::kOwn && op.reorder != CompileOptions::Reorder::None),
        // only when the threshold can be reached below the node budget of this attempt (never in the
        // small-budget first preprocessing attempt of compile(), never on modules that stay small)
        dynamic(reorder && op.reorder_at > 0 && op.reorder_at < op.node_budget),
        next_sift(op.reorder_at) {
    const auto& nodes = pdag.nodes();
    value.reserve(mod.gates.size() + order.size());
    for (uint32_t slot = 0; slot < order.size(); ++slot) value[order[slot]] = ops.var(slot);
    for (uint32_t g : mod.gates)
      for (Lit a : nodes[g].args) uses[lit_node(a)]++;
    for (uint32_t o2 : mod.outputs) uses[o2] += 1u << 30;
  }

  Ref arg_edge(Lit a) {  // owned
    uint32_t u = lit_node(a);
    if (u == 0) return ops.constant(!lit_neg(a));
    return ops.literal(value.at(u), lit_neg(a));
  }
  void collect_live() {
    live.clear();
    for (auto& kv : value) live.push_back(kv.second);  // order is irrelevant (GC marks, sift counts)
  }
  void sift([[maybe_unused]] const std::vector<Ref>& roots) {
    if constexpr (Ops::kOwn) {
      auto t0 = std::chrono::steady_clock::now();
      Bdd::SiftStats st = ops.bdd.sift(roots, sift_options(opt, ops.bdd.live_nodes()));
      log->sifts++;
      log->swaps += st.swaps;
      if (std::getenv("FTA_DEBUG"))  // diagnostics only: time never influences any decision
        std::fprintf(stderr, "sift: %zu -> %zu nodes, %zu swaps, %zu passes, work %zu, %.0f ms\n", st.before, st.after,
                     st.swaps, st.passes, st.work,
                     std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count());
    }
  }

  /// Builds the remaining gates; *progress = gates built so far.
  void run(bool final_build, size_t* progress) {
    const auto& nodes = pdag.nodes();
    *progress = next_gate;
    for (; next_gate < mod.gates.size(); ++next_gate) {
      const uint32_t g = mod.gates[next_gate];
      const Pdag::Node& nd = nodes[g];
      Ref r{};
      for (bool retried = false;;) {
        args.clear();
        for (Lit a : nd.args) args.push_back(arg_edge(a));
        try {
          switch (nd.kind) {
            case Pdag::And:
            case Pdag::Or: {
              std::stable_sort(args.begin(), args.end(), [&](Ref a, Ref b) { return ops.level(a) > ops.level(b); });
              bool is_or = nd.kind == Pdag::Or;
              r = ops.constant(!is_or);
              sub_done = 0;
              for (Ref e : args) {
                Ref t = is_or ? ops.Or(r, e) : ops.And(r, e);
                ops.release(r);
                r = t;
                ++sub_done;
              }
              sub_done = 0;
              break;
            }
            case Pdag::AtLeast: r = ops.AtLeast(nd.k, args); break;
            case Pdag::Xor: r = ops.Xor(args[0], args[1]); break;
            default: throw Error("internal: unexpected node kind in module");
          }
          for (Ref e : args) ops.release(e);
          break;
        } catch (const BudgetExceeded&) {
          // "sift when stuck": in the final (full-budget) build, sift the BDDs built so far once and
          // retry this gate from scratch with the new order (own engine only)
          if (!dynamic || !final_build || retried) throw;
          if constexpr (Ops::kOwn) {
            retried = true;
            collect_live();
            sift(live);
            next_sift = std::max(opt.reorder_at, 2 * ops.bdd.live_nodes());
            next_gc = 2 * ops.bdd.live_nodes();
          }
        }
      }
      value[g] = r;
      *progress = next_gate + 1;
      if constexpr (Ops::kOwn) created_done = ops.bdd.counters().created;
      for (Lit a : nd.args) {
        auto it = uses.find(lit_node(a));
        if (it != uses.end() && --it->second == 0) {
          auto v = value.find(it->first);
          ops.release(v->second);
          value.erase(v);
        }
      }
      if constexpr (Ops::kOwn) {
        Bdd& bdd = ops.bdd;
        // the root list only when a collection is due (building it after every gate costs
        // O(gates x live values) per module)
        if (bdd.gc_due()) {
          collect_live();
          bdd.maybe_gc(live);
        }
        // live_nodes() includes garbage: collect first and sift only if the live BDDs are large
        // (next_gc doubles, so the extra collections are amortized)
        if (dynamic && bdd.live_nodes() >= std::max(next_sift, next_gc)) {
          collect_live();
          bdd.gc(live);
          if (bdd.live_nodes() >= next_sift) {
            sift(live);
            next_sift = std::max(opt.reorder_at, 2 * bdd.live_nodes());
          }
          next_gc = 2 * bdd.live_nodes();
        }
      }
    }
  }

  /// The module's circuit (after run() completed).
  Circuit finish(const std::vector<uint32_t>& order, std::vector<uint32_t>* level_vars, double* freeze_ms) {
    std::vector<Ref> outs;
    for (uint32_t o : mod.outputs) outs.push_back(value.at(o));
    const auto t_freeze = std::chrono::steady_clock::now();
    Circuit c;
    if constexpr (Ops::kOwn) {
      Bdd& bdd = ops.bdd;
      if (reorder && opt.reorder_final_at && bdd.num_vars() > 1) {
        value.clear();
        bdd.gc(outs);  // size of the final BDD alone (the circuit), garbage excluded
        if (bdd.live_nodes() >= opt.reorder_final_at) sift(outs);
      }
      level_vars->clear();
      for (uint32_t l = 0; l < bdd.num_vars(); ++l) level_vars->push_back(bdd.var_at_level(l));
      c = freeze(bdd, outs);
    } else {
      // static order: level l holds input slot l
      level_vars->resize(order.size());
      for (uint32_t l = 0; l < order.size(); ++l) (*level_vars)[l] = l;
      c = ops.finish(outs);
      for (auto& kv : value) ops.release(kv.second);
    }
    *freeze_ms += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_freeze).count();
    return c;
  }
};

template <class Ops>
Circuit build_module(Ops& ops, const Pdag& pdag, const Pdag::Module& mod, const std::vector<uint32_t>& order,
                     size_t* progress, const CompileOptions& opt, bool final_build, std::vector<uint32_t>* level_vars,
                     ReorderLog* log, double* freeze_ms) {
  *progress = 0;
  ModuleBuild<Ops> mb(ops, pdag, mod, order, opt, log);
  mb.run(final_build, progress);
  return mb.finish(order, level_vars, freeze_ms);
}

struct ModuleClocks {  // diagnostics only (Compiled::Stats)
  double race = 0, race_call = 0, build = 0, order = 0;
  uint64_t created = 0, race_created = 0, lookups = 0;  // deterministic work counters (own engine)
};

/// Deterministic work counters of the own package (zero for other engines): nodes created and
/// computed-cache lookups.
template <class Ops>
std::pair<uint64_t, uint64_t> work_counters(const Ops& ops) {
  if constexpr (Ops::kOwn) {
    const Bdd::Counters& c = ops.bdd.counters();
    return {c.created, c.and_lookups + c.ite_lookups};
  } else {
    return {0, 0};
  }
}

const bool g_race_debug = std::getenv("FTA_RACE_DEBUG") != nullptr;

double ms_since(std::chrono::steady_clock::time_point t0) {
  return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

/// Variable order k of module mi (computed on first use; the time counts as order selection).
const std::vector<uint32_t>& timed_order(const Pdag& pdag, size_t mi, size_t k, ModuleClocks* clk) {
  const auto t0 = std::chrono::steady_clock::now();
  const std::vector<uint32_t>& o = pdag.input_order(mi, k);
  if (clk) clk->order += ms_since(t0);
  return o;
}

/// A race attempt of the last race round that hit its budget, kept for the full-budget build of the
/// same order (own engine, static order only): its build state and its manager, swapped out of the
/// working manager while the other orders run.
template <class Ops>
struct KeptAttempt {
  std::unique_ptr<ModuleBuild<Ops>> build;
  std::unique_ptr<Bdd> mgr;
  size_t k = 0;
  double ms = 0;            // time of the attempt (counted as build, not as discarded race, once resumed)
  uint64_t created = 0;     // nodes it created
  uint64_t created0 = 0;    // its manager's created counter when the attempt started
};

/// Kept race attempts of one module: the best one of the last round (Phase 2C), or with escalation
/// rounds (Phase 2F) one per candidate order; the last round's candidates, best first; and (Phase 2G)
/// every order of the last fresh round (1M, before any escalation), best first.
template <class Ops>
struct RaceKeep {
  std::vector<KeptAttempt<Ops>> slots;
  std::vector<size_t> ranked;
  std::vector<size_t> ranked_fresh;
  std::vector<uint64_t> lookups;  // computed-cache lookups of each order's failed race attempts (Phase 2H)
  KeptAttempt<Ops>* find(size_t k) {  // the kept attempt of order k, if any
    for (auto& s : slots)
      if (s.build && s.k == k) return &s;
    return nullptr;
  }
  KeptAttempt<Ops>* slot(size_t k) {  // the slot of order k (with or without an attempt), if any
    for (auto& s : slots)
      if (s.mgr && s.k == k) return &s;
    return nullptr;
  }
};

/// Deterministic per-module race over the variable orders of the portfolio (decided by node
/// budgets and gate counts, never by time): every order with 64K live nodes, then every order with
/// 1M. If an attempt finishes, its circuit is the result (returns true); otherwise `chosen` is the
/// order that built the most gates in the last round (ties: the attempt run first), for the
/// full-budget build. (Phase 2 tried cheaper schedules, e.g. only the better half at 512K: they lost
/// trees through worse choices; bench/p2.) Phase 2C: the last round runs the orders by decreasing
/// progress of the first round (below); with the own engine and a static order, the attempt of the
/// chosen order is kept, so that the full-budget build continues it instead of starting over.
/// True if the module is a tree: no input and no internal gate has two parents inside the module
/// (a read-once function; every depth-first order gives a BDD linear in the inputs).
bool is_tree(const Pdag& pdag, const Pdag::Module& mod) {
  std::vector<uint32_t> kids;
  for (uint32_t g : mod.gates)
    for (Lit a : pdag.nodes()[g].args)
      if (lit_node(a) != 0) kids.push_back(lit_node(a));
  std::sort(kids.begin(), kids.end());
  return std::adjacent_find(kids.begin(), kids.end()) == kids.end();
}

/// Phase 2F diagnostics (FTA_RACE_ORACLE=1, own engine): for a module that no order finished at 1M,
/// builds every order of the race separately, continuing with budgets 1M, 4M, 16M and the full budget
/// (work limit 4e8 cache lookups per order), and prints the progress at each budget and the outcome.
/// Changes no decision (the manager is reset afterwards by the caller).
const bool g_race_oracle = std::getenv("FTA_RACE_ORACLE") != nullptr;
template <class Ops>
void race_oracle(Ops& ops, const Pdag& pdag, size_t mi, const CompileOptions& opt, size_t first, size_t end,
                 ReorderLog& reorder) {
  const Pdag::Module& mod = pdag.modules()[mi];
  // Phase 2H (diagnostics): FTA_RACE_ORACLE_BUDGET = last stage's live nodes (default: the full budget;
  // below it the process stays under a 3 GB memory limit), FTA_RACE_ORACLE_WORK = lookups per order
  const char* ob = std::getenv("FTA_RACE_ORACLE_BUDGET");
  const char* ow = std::getenv("FTA_RACE_ORACLE_WORK");
  const size_t last = ob ? std::min<size_t>(std::stoull(ob), opt.node_budget) : opt.node_budget;
  const uint64_t work = ow ? std::stoull(ow) : 400'000'000ull;
  for (size_t k = first; k < end; ++k) {
    const std::vector<uint32_t>& order = pdag.input_order(mi, k);
    bool dup = false;
    for (size_t j = first; j < k && !dup; ++j) dup = pdag.input_order(mi, j) == order;
    if (dup) {
      std::fprintf(stderr, "oracle m%zu k%zu same\n", mi, k);
      continue;
    }
    const auto t0 = std::chrono::steady_clock::now();
    ops.reset((uint32_t)mod.inputs.size(), (size_t)1 << 20);
    const auto w0 = work_counters(ops);
    ops.bdd.set_work_limit(w0.second + work);
    ModuleBuild<Ops> mb(ops, pdag, mod, order, opt, &reorder);
    size_t prog = 0;
    const size_t budgets[4] = {(size_t)1 << 20, (size_t)1 << 22, (size_t)1 << 24, last};
    for (size_t bi = 0; bi < 4; ++bi) {
      if (bi) ops.bdd.set_budget(budgets[bi]);
      try {
        mb.run(false, &prog);
        std::vector<uint32_t> lv;
        double fz = 0;
        Circuit c = mb.finish(order, &lv, &fz);
        const auto w1 = work_counters(ops);
        std::fprintf(stderr, "oracle m%zu k%zu ok b%zu peak %zu created %llu lookups %llu circuit %zu %.2f ms\n", mi, k,
                     budgets[bi], ops.peak(), (unsigned long long)(w1.first - w0.first),
                     (unsigned long long)(w1.second - w0.second), (size_t)c.size(), ms_since(t0));
        break;
      } catch (const BudgetExceeded&) {
        const auto w1 = work_counters(ops);
        const bool over = w1.second - w0.second > work;
        std::fprintf(stderr, "oracle m%zu k%zu %s b%zu prog %zu sub %zu peak %zu created %llu cost %llu lookups %llu %.2f ms\n",
                     mi, k, over ? "WORK" : "FAIL", budgets[bi], prog, mb.sub_done, ops.peak(),
                     (unsigned long long)(w1.first - w0.first), (unsigned long long)(mb.created_done - w0.first),
                     (unsigned long long)(w1.second - w0.second), ms_since(t0));
        if (over || budgets[bi] >= last) break;
      }
    }
  }
}

template <class Ops>
bool race_orders(Ops& ops, const Pdag& pdag, size_t mi, const CompileOptions& opt, Circuit& circuit, size_t& chosen,
                 std::vector<uint32_t>& level_vars, ReorderLog& reorder, double& freeze_ms, size_t& peak,
                 ModuleClocks* clk, RaceKeep<Ops>* keep) {
  const Pdag::Module& mod = pdag.modules()[mi];
  const size_t n_orders = opt.pdag.auto_order ? mod.input_orders.size() : 1;
  chosen = 0;
  if (keep) {
    keep->ranked.clear();
    keep->ranked_fresh.clear();
    keep->lookups.assign(n_orders, 0);
  }
  if (n_orders <= 1) return false;
  // Phase 2E policies: orders used without a race on trees and on small modules
  size_t first = 0;
  if (opt.race_tree_direct) {
    if (is_tree(pdag, mod)) return false;  // entry 0, full budget
    first = 1;
  }
  if (opt.race_small_direct >= 0 && (size_t)opt.race_small_direct < n_orders &&
      mod.inputs.size() <= opt.race_small_inputs) {
    chosen = (size_t)opt.race_small_direct;
    return false;
  }
  const size_t end = std::min(n_orders, opt.race_end);
  if (end <= first + 1) {
    chosen = first;
    return false;
  }
  std::vector<size_t> progress(n_orders, 0);
  // AND/OR arguments combined in the gate where the last attempt stopped (race_sub)
  std::vector<size_t> sub(n_orders, 0);
  // nodes created up to the last completed gate of the last attempt (tie-break of race_tie_cost)
  std::vector<uint64_t> cost(n_orders, 0);
  auto better = [&](size_t a, size_t b) {  // attempt a strictly better than b (equal: the one run first)
    if (progress[a] != progress[b]) return progress[a] > progress[b];
    if (opt.race_sub && sub[a] != sub[b]) return sub[a] > sub[b];
    return opt.race_tie_cost && cost[a] < cost[b];
  };
  // Rounds: every order at 64K, then at 1M (fresh attempts); Phase 2F: then optionally escalation
  // rounds (race_escalate) that continue the kept attempts of the best candidates of the previous
  // round with a larger budget (own engine, static order).
  struct Round {
    size_t budget, candidates;
    bool resume;
  };
  std::vector<Round> rounds{{opt.race_budgets[0], SIZE_MAX, false}, {opt.race_budgets[1], SIZE_MAX, false}};
  bool escalate = false;
  if constexpr (Ops::kOwn)
    escalate = keep && !opt.race_escalate.empty() && opt.reorder == CompileOptions::Reorder::None;
  if (escalate)
    for (const auto& e : opt.race_escalate) rounds.push_back({e.first, std::max<size_t>(e.second, 1), true});
  // Last round (Phase 2C): the orders run in order of the previous round's progress (most gates
  // first; ties: portfolio order). With equal progress in the last round (common: all orders fail
  // at the module's last gate), the order that got furthest in the first round is chosen.
  std::vector<size_t> run_order;
  for (size_t k = first; k < end; ++k) run_order.push_back(k);
  for (size_t bi = 0; bi < rounds.size(); ++bi) {
    const size_t budget = rounds[bi].budget;
    if (budget >= opt.node_budget) break;
    const bool last_round = bi + 1 == rounds.size() || rounds[bi + 1].budget >= opt.node_budget;
    // Phase 2E: in the first race_smallest_rounds rounds every order is built and the smallest
    // finished BDD is kept (ties: the attempt run first)
    const bool smallest = (int)bi < opt.race_smallest_rounds;
    // keep failed attempts for a later continuation: the best one of the last round (Phase 2C), or
    // with escalation every one from the 1M round on
    bool keep_round = false;
    if constexpr (Ops::kOwn)
      keep_round = keep && opt.reorder == CompileOptions::Reorder::None && (escalate ? bi >= 1 : last_round);
    if (bi > 0)
      std::stable_sort(run_order.begin(), run_order.end(), better);
    if (rounds[bi].resume) {
      // candidates: the best kept attempts of the previous round (an order identical to an earlier
      // one was skipped there and has no attempt of its own)
      std::vector<size_t> cand;
      for (size_t k : run_order)
        if (cand.size() < rounds[bi].candidates && keep->find(k)) cand.push_back(k);
      for (auto& s : keep->slots)
        if (s.build && std::find(cand.begin(), cand.end(), s.k) == cand.end()) {
          s.build.reset();
          s.mgr.reset();
        }
      run_order = cand;
      if (run_order.empty()) break;
    }
    size_t best = 0;  // best attempt of this round so far (index)
    bool have_best = false;
    // smallest finished attempt of this round (smallest rule)
    bool have_fin = false;
    Circuit fin_circuit;
    std::vector<uint32_t> fin_lv, lv;
    size_t fin_k = 0;
    double fin_ms = 0;
    uint64_t fin_created = 0;
    for (size_t ri = 0; ri < run_order.size(); ++ri) {
      const size_t k = run_order[ri];
      const std::vector<uint32_t>& order = timed_order(pdag, mi, k, clk);
      if (opt.race_dedupe && !rounds[bi].resume) {  // the same order gives the same outcome as its earlier attempt
        size_t same = SIZE_MAX;
        for (size_t rj = 0; rj < ri && same == SIZE_MAX; ++rj)
          if (pdag.input_order(mi, run_order[rj]) == order) same = run_order[rj];
        if (same != SIZE_MAX) {
          progress[k] = progress[same];
          sub[k] = sub[same];
          cost[k] = cost[same];
          continue;
        }
      }
      const auto t_try = std::chrono::steady_clock::now();
      const double calls0 = g_engine_call_ms;
      std::unique_ptr<ModuleBuild<Ops>> mb;
      // earlier part of a continued attempt (its time and nodes; counted as race until used)
      double prev_ms = 0;
      uint64_t prev_created = 0, created0 = 0;
      if constexpr (Ops::kOwn) {
        if (rounds[bi].resume) {
          KeptAttempt<Ops>* s = keep->find(k);
          std::swap(ops.bdd, *s->mgr);
          mb = std::move(s->build);
          prev_ms = s->ms;
          prev_created = s->created;
          created0 = s->created0;
          ops.bdd.set_budget(budget);
        }
      }
      const auto w0 = work_counters(ops);
      if (!mb) {
        ops.reset((uint32_t)mod.inputs.size(), budget);
        created0 = w0.first;
      }
      if constexpr (Ops::kOwn) {
        if (opt.race_work_factor) ops.bdd.set_work_limit(w0.second + opt.race_work_factor * budget);
        else if (rounds[bi].resume) ops.bdd.set_work_limit(UINT64_MAX);
      }
      try {
        if (!mb) {
          progress[k] = 0;
          mb = std::make_unique<ModuleBuild<Ops>>(ops, pdag, mod, order, opt, &reorder);
        }
        mb->run(false, &progress[k]);
        Circuit c = mb->finish(order, &lv, &freeze_ms);
        peak = std::max(peak, ops.peak());
        const auto w1 = work_counters(ops);
        const double ms = ms_since(t_try);
        if (g_race_debug)
          std::fprintf(stderr, "race m%zu in%zu g%zu k%zu b%zu ok prog %zu peak %zu created %llu circuit %zu %.2f ms\n", mi,
                       mod.inputs.size(), mod.gates.size(), k, budget, progress[k], ops.peak(),
                       (unsigned long long)(w1.first - w0.first), (size_t)c.size(), ms);
        if (clk) {
          clk->created += w1.first - w0.first;
          clk->lookups += w1.second - w0.second;
        }
        if (!smallest) {
          circuit = std::move(c);
          level_vars = lv;
          chosen = k;
          if (clk) {
            clk->build += ms + prev_ms;
            clk->race -= prev_ms;
            clk->race_created -= prev_created;
          }
          if (keep) keep->slots.clear();
          return true;
        }
        // smallest rule: counted as discarded race work until it is the final choice
        if (clk) {
          clk->race += ms;
          clk->race_call += g_engine_call_ms - calls0;
          clk->race_created += w1.first - w0.first;
        }
        if (!have_fin || c.size() < fin_circuit.size()) {
          have_fin = true;
          fin_circuit = std::move(c);
          fin_lv = lv;
          fin_k = k;
          fin_ms = ms;
          fin_created = w1.first - w0.first;
        }
      } catch (const BudgetExceeded&) {
        // a discarded race attempt (diagnostics only)
        const double ms = ms_since(t_try);
        const auto w1 = work_counters(ops);
        if (clk) {
          clk->race += ms;
          clk->race_call += g_engine_call_ms - calls0;
          clk->created += w1.first - w0.first;
          clk->race_created += w1.first - w0.first;
          clk->lookups += w1.second - w0.second;
        }
        if (keep) keep->lookups[k] += w1.second - w0.second;
        sub[k] = mb ? mb->sub_done : 0;
        cost[k] = mb && mb->created_done >= created0 ? mb->created_done - created0 : 0;
        if (g_race_debug)
          std::fprintf(stderr, "race m%zu in%zu g%zu k%zu b%zu FAIL prog %zu sub %zu peak %zu created %llu cost %llu lookups %llu %.2f ms\n", mi,
                       mod.inputs.size(), mod.gates.size(), k, budget, progress[k], sub[k],
                       ops.peak(), (unsigned long long)(w1.first - w0.first), (unsigned long long)cost[k],
                       (unsigned long long)(w1.second - w0.second), ms);
        peak = std::max(peak, ops.peak());
        // the best attempt so far: strictly more gates (ties go to the attempt run first, as in the
        // choice below)
        const bool new_best = !have_best || better(k, best);
        if (new_best) {
          have_best = true;
          best = k;
        }
        if constexpr (Ops::kOwn) {
          if (keep_round && mb && (escalate || new_best)) {
            // escalation: every attempt is kept (own slot); otherwise only the best one (slot 0)
            KeptAttempt<Ops>* s = escalate ? keep->slot(k) : nullptr;
            if (!s) {
              if (escalate || keep->slots.empty()) keep->slots.emplace_back();
              s = escalate ? &keep->slots.back() : &keep->slots[0];
            }
            if (!s->mgr) s->mgr = std::make_unique<Bdd>(opt.node_budget);
            std::swap(ops.bdd, *s->mgr);
            s->build = std::move(mb);
            s->k = k;
            s->ms = prev_ms + ms;
            s->created = prev_created + (w1.first - w0.first);
            s->created0 = created0;
          }
        }
      }
    }
    if (have_fin) {
      circuit = std::move(fin_circuit);
      level_vars = fin_lv;
      chosen = fin_k;
      if (clk) {
        clk->race -= fin_ms;
        clk->build += fin_ms;
        clk->race_created -= fin_created;
      }
      if (keep) keep->slots.clear();
      return true;
    }
    // the order that built the most gates (ties: the one run first)
    size_t c = run_order[0];
    for (size_t k : run_order)
      if (better(k, c)) c = k;
    chosen = c;
    if (keep) {
      keep->ranked = run_order;
      std::stable_sort(keep->ranked.begin(), keep->ranked.end(), better);
      if (!rounds[bi].resume) keep->ranked_fresh = keep->ranked;  // every raced order (Phase 2G)
    }
  }
  if constexpr (Ops::kOwn)
    if (g_race_oracle) race_oracle(ops, pdag, mi, opt, first, end, reorder);
  return false;
}

/// Inner nodes of the function `e` of circuit c: with complement edges (canonical form) and without
/// (a plain ROBDD, as in BuDDy: f and ¬f are different nodes).
std::pair<size_t, size_t> count_nodes(const Circuit& c, uint32_t e) {
  std::vector<uint8_t> seen(c.size(), 0);  // bit 0/1: reached with parity 0/1; bit 2: counted
  size_t ce = 0, plain = 0;
  std::vector<uint32_t> st{e};
  while (!st.empty()) {
    uint32_t x = st.back();
    st.pop_back();
    uint32_t u = x >> 1, par = x & 1u;
    if (u == 0 || (seen[u] & (1u << par))) continue;
    seen[u] |= (uint8_t)(1u << par);
    ++plain;
    if (!(seen[u] & 4u)) {
      seen[u] |= 4u;
      ++ce;
    }
    st.push_back(c.lo[u] ^ par);
    st.push_back(c.hi[u] ^ par);
  }
  return {ce, plain};
}

/// Writes the BDD operation trace of the final builds (docs/BDD_TRACES.md): all modules, children
/// first, on one manager without reset, each with its chosen order; then the roots and the node
/// counts of every module output. analyze() appends the atom probabilities and expected values.
void write_trace(const std::string& path, const Pdag& pdag, const Instance& in, const std::vector<size_t>& chosen,
                 const std::vector<size_t>& circuit_sizes, const CompileOptions& opt) {
  if (opt.reorder != CompileOptions::Reorder::None) throw Error("--record-trace needs a static order (no --reorder)");
  const auto& nodes = pdag.nodes();
  const auto& mods = pdag.modules();
  auto output_index = [&](uint32_t u, int* m) -> size_t {
    *m = pdag.module_of(u);
    if (*m < 0) throw Error("internal: module input is not a module root");
    const auto& outs = mods[(size_t)*m].outputs;
    size_t k = (size_t)(std::find(outs.begin(), outs.end(), u) - outs.begin());
    if (k == outs.size()) throw Error("internal: module input is not a module output");
    return k;
  };
  uint32_t nvars = 0;
  for (const auto& mod : mods) nvars = std::max(nvars, (uint32_t)mod.inputs.size());
  std::unique_ptr<std::FILE, int (*)(std::FILE*)> file(std::fopen(path.c_str(), "w"), &std::fclose);
  if (!file) throw Error("cannot write trace file " + path);
  std::string text = "vibefta-bdd-trace 1\n";  // buffer, written to the file in blocks
  char buf[256];
  text.append(buf, (size_t)std::snprintf(buf, sizeof buf, "vars %u\nmodules %zu\n", nvars, mods.size()));
  std::unique_ptr<BddEngine> eng = make_bdd_engine("own-iface", {});
  eng->reset(nvars, std::numeric_limits<size_t>::max());
  TraceOps ops{*eng, text, file.get(), {}, {}, {}};
  std::string counts;
  for (size_t mi = 0; mi < mods.size(); ++mi) {
    const Pdag::Module& mod = mods[mi];
    const std::vector<uint32_t>& order = pdag.input_order(mi, chosen[mi]);
    text.append(buf, (size_t)std::snprintf(buf, sizeof buf, "module %zu inputs %zu gates %zu outputs %zu order %zu\n", mi,
                                           order.size(), mod.gates.size(), mod.outputs.size(), chosen[mi]));
    for (uint32_t s = 0; s < order.size(); ++s) {
      const uint32_t u = order[s];
      int m = -1;
      if (nodes[u].kind == Pdag::Var)
        text += "input " + std::to_string(s) + " atom " + std::to_string(nodes[u].atom) + " " +
                in.atoms()[nodes[u].atom].name + "\n";
      else {
        size_t k = output_index(u, &m);
        text.append(buf, (size_t)std::snprintf(buf, sizeof buf, "input %u module %d %zu\n", s, m, k));
      }
    }
    size_t prog = 0;
    std::vector<uint32_t> lv;
    ReorderLog log;
    double fz = 0;
    Circuit c = build_module(ops, pdag, mod, order, &prog, opt, true, &lv, &log, &fz);
    if (c.size() != circuit_sizes[mi]) throw Error("internal: recorded module build differs from the compiled one");
    text += "end\n";
    for (size_t k = 0; k < c.outputs.size(); ++k) {
      auto [ce, plain] = count_nodes(c, c.outputs[k]);
      counts.append(buf, (size_t)std::snprintf(buf, sizeof buf, "nodes %zu %zu %zu %zu\n", mi, k, ce, plain));
    }
  }
  for (size_t r = 0; r < pdag.roots().size(); ++r) {
    const Lit l = pdag.roots()[r];
    const uint32_t u = lit_node(l);
    int m = -1;
    if (u == 0) text.append(buf, (size_t)std::snprintf(buf, sizeof buf, "root %zu const %d\n", r, lit_neg(l) ? 0 : 1));
    else if (nodes[u].kind == Pdag::Var)
      text.append(buf, (size_t)std::snprintf(buf, sizeof buf, "root %zu atom %u %d\n", r, nodes[u].atom, lit_neg(l) ? 1 : 0));
    else {
      size_t k = output_index(u, &m);
      text.append(buf, (size_t)std::snprintf(buf, sizeof buf, "root %zu module %d %zu %d\n", r, m, k, lit_neg(l) ? 1 : 0));
    }
  }
  text += counts;
  ops.flush();
  if (std::fflush(file.get()) != 0 || std::ferror(file.get())) throw Error("cannot write trace file " + path);
}

}  // namespace

static Compiled compile_with(const Model& m, const Instance& in, const std::vector<std::string>& roots,
                             const CompileOptions& opt);

// Failed attempts of the preprocessing portfolio (diagnostics: Compiled::Stats::retry_ms).
thread_local double t_retry_ms = 0, t_retry_call_ms = 0;
thread_local size_t t_fallback_builds = 0;  // race fallback builds of this compile() (diagnostics)
thread_local int t_attempt = 0;  // compile_with calls of this compile() (research hook FTA_DUMP_STUDY)

namespace {
// Research hook (variable-order study, bench/orderstudy): FTA_DUMP_STUDY=<file> appends every
// module of every preprocessing attempt as a self-contained Boolean function with all static
// orders, written before the BDD builds (so modules of runs that are stopped are kept), and one
// result line per module as soon as it is compiled. Off when unset; it never changes a result.
// Format (text):
//   module <attempt> <index> inputs <n> gates <g> outputs <o> p9 <0|1>
//   inkind <n tokens: e = basic event, m<j> = output of module j (same attempt)>
//   horder <name> <n input indices, top variable first>  (one line per order of all_orders()
//                                                          except min-span: ten lines)
//   portfolio <names of the raced orders, in race order>
//   gate and|or|xor|atleast <k> <m> <lit_1> ... <lit_m>   (children before parents)
//   output <lit>
//   end
//   result <attempt> <index> status ok|failed chosen <name> circuit <nodes> peak <nodes>
// Inputs are numbered in the module's canonical depth-first order (Pdag::Module::dfs_inputs).
// A literal is 2*ref + negated; ref < n is input ref, ref >= n is gate ref - n.
std::mutex g_study_mu;
void study_write_modules(const char* path, const Pdag& pdag, int attempt, bool p9) {
  std::FILE* f = std::fopen(path, "a");
  if (!f) return;
  const auto& nodes = pdag.nodes();
  std::vector<PdagOptions::Order> names;  // the order of Module::study_orders
  for (auto o : PdagOptions::all_orders())
    if (o != PdagOptions::Order::MinSpan) names.push_back(o);
  for (size_t mi = 0; mi < pdag.modules().size(); ++mi) {
    const Pdag::Module& mod = pdag.modules()[mi];
    const std::vector<uint32_t>& canon = mod.dfs_inputs;
    std::unordered_map<uint32_t, long> ref;  // node -> ref
    for (size_t i = 0; i < canon.size(); ++i) ref[canon[i]] = (long)i;
    for (size_t g = 0; g < mod.gates.size(); ++g) ref[mod.gates[g]] = (long)(canon.size() + g);
    auto lit = [&](Lit l) -> long {
      if (lit_node(l) == 0) return lit_neg(l) ? -3 : -2;  // constants (should not occur)
      auto it = ref.find(lit_node(l));
      return it == ref.end() ? -9 : 2 * it->second + (lit_neg(l) ? 1 : 0);
    };
    std::fprintf(f, "module %d %zu inputs %zu gates %zu outputs %zu p9 %d\ninkind", attempt, mi, canon.size(),
                 mod.gates.size(), mod.outputs.size(), p9 ? 1 : 0);
    for (uint32_t u : canon) {
      if (nodes[u].kind == Pdag::Var) std::fprintf(f, " e");
      else std::fprintf(f, " m%d", pdag.module_of(u));
    }
    std::fprintf(f, "\n");
    for (size_t k = 0; k < mod.study_orders.size() && k < names.size(); ++k) {
      std::fprintf(f, "horder %s", PdagOptions::order_name(names[k]));
      for (uint32_t u : mod.study_orders[k]) std::fprintf(f, " %ld", ref.count(u) ? ref[u] : -9L);
      std::fprintf(f, "\n");
    }
    std::fprintf(f, "portfolio");
    for (auto o : mod.order_kinds) std::fprintf(f, " %s", PdagOptions::order_name(o));
    std::fprintf(f, "\n");
    for (uint32_t gnode : mod.gates) {
      const auto& nd = nodes[gnode];
      const char* op = nd.kind == Pdag::And ? "and" : nd.kind == Pdag::Or ? "or" : nd.kind == Pdag::Xor ? "xor" : "atleast";
      std::fprintf(f, "gate %s %u %zu", op, nd.k, nd.args.size());
      for (Lit a : nd.args) std::fprintf(f, " %ld", lit(a));
      std::fprintf(f, "\n");
    }
    for (uint32_t o : mod.outputs) std::fprintf(f, "output %ld\n", lit(mk_lit(o)));
    std::fprintf(f, "end\n");
  }
  std::fclose(f);
}
void study_write_result(const char* path, const Pdag& pdag, int attempt, size_t mi, bool failed, size_t chosen,
                        size_t circuit, size_t peak) {
  std::lock_guard<std::mutex> lock(g_study_mu);
  std::FILE* f = std::fopen(path, "a");
  if (!f) return;
  const auto& kinds = pdag.modules()[mi].order_kinds;
  std::fprintf(f, "result %d %zu status %s chosen %s circuit %zu peak %zu\n", attempt, mi, failed ? "failed" : "ok",
               chosen < kinds.size() ? PdagOptions::order_name(kinds[chosen]) : "?", circuit, peak);
  std::fclose(f);
}
}  // namespace
static Compiled compile_attempt(const Model& m, const Instance& in, const std::vector<std::string>& roots,
                                const CompileOptions& opt) {
  const auto t0 = std::chrono::steady_clock::now();
  const double calls0 = g_engine_call_ms;
  try {
    return compile_with(m, in, roots, opt);
  } catch (const BudgetExceeded&) {
    t_retry_ms += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    t_retry_call_ms += g_engine_call_ms - calls0;
    throw;
  }
}

static Compiled compile_portfolio(const Model& m, const Instance& in, const std::vector<std::string>& roots,
                                  const CompileOptions& opt) {
  if (!opt.pdag.optimize || !opt.auto_preprocess) return compile_attempt(m, in, roots, opt);
  // Deterministic preprocessing portfolio (decided by node budgets, never by time): with Boolean
  // optimization (P9) at the full budget; only if that fails, without P9 at the full budget.
  // Research switch FTA_PREPROC: "round1" = the scheme of the first benchmark round (without P9 at
  // 256K nodes, then P9, then without P9); "escalate" = P9 / without P9 alternating at 64K, 1M, full.
  // A step: (P9 on, node budget).
  const size_t full = opt.node_budget;
  const char* env = std::getenv("FTA_PREPROC");
  const std::string strategy = env ? env : "p9-first";
  std::vector<std::pair<bool, size_t>> steps{{true, full}, {false, full}};
  if (strategy == "round1") steps = {{false, (size_t)1 << 18}, {true, full}, {false, full}};
  else if (strategy == "escalate")
    steps = {{true, (size_t)1 << 16}, {false, (size_t)1 << 16}, {true, (size_t)1 << 20}, {false, (size_t)1 << 20},
             {true, full}, {false, full}};
  for (size_t k = 0;; ++k) {
    CompileOptions b = opt;
    b.pdag.optimize = steps[k].first;
    b.node_budget = std::min(full, steps[k].second);
    if (k + 1 == steps.size()) return compile_attempt(m, in, roots, b);
    try {
      return compile_attempt(m, in, roots, b);
    } catch (const BudgetExceeded&) {
    }
  }
}

void apply_race_policy(const std::string& policy, CompileOptions& o) {
  using Order = PdagOptions::Order;
  std::string base = policy;
  if (base == "u" || base.rfind("u+", 0) == 0)
    base = "pf:rsloan-span,dfs,sloan,dfs-shared-first,force,force-span+w8+sub+e4x3+e16x2+fb" + base.substr(1);
  if (base == "pu" || base.rfind("pu+", 0) == 0) base = "pf:dfs,sloan,dfs-shared-first,force,force-span+w8" + base.substr(2);
  bool s2 = false, topo16 = false;
  uint64_t work = 0, cap = 0;
  bool tie_cost = false, sub = false, fallback = false, fallback_all = false;
  std::vector<std::pair<size_t, size_t>> escalate;
  for (;;) {
    const size_t plus = base.rfind('+');
    if (plus == std::string::npos) break;
    const std::string suffix = base.substr(plus + 1);
    if (suffix == "s2") s2 = true;
    else if (suffix == "topo16") topo16 = true;
    else if (suffix == "tc") tie_cost = true;
    else if (suffix == "sub") sub = true;
    else if (suffix == "fb") fallback = true;
    else if (suffix == "fba") fallback = fallback_all = true;
    else if (suffix.size() > 3 && suffix[0] == 'e' && suffix.find('x') != std::string::npos &&
             suffix.find_first_not_of("0123456789x", 1) == std::string::npos) {
      const size_t x = suffix.find('x');
      const size_t mb = std::stoull(suffix.substr(1, x - 1)), n = std::stoull(suffix.substr(x + 1));
      if (mb == 0 || n == 0) throw Error("race policy: bad suffix '" + suffix + "'");
      escalate.insert(escalate.begin(), {mb << 20, n});
    }
    else if (suffix.size() > 1 && suffix[0] == 'w' && suffix.find_first_not_of("0123456789", 1) == std::string::npos)
      work = std::stoull(suffix.substr(1));
    else if (suffix.size() > 3 && suffix.rfind("cap", 0) == 0 &&
             suffix.find_first_not_of("0123456789", 3) == std::string::npos) {
      cap = std::stoull(suffix.substr(3));
      if (cap == 0) throw Error("race policy: bad suffix '" + suffix + "'");
    } else throw Error("race policy: unknown suffix '" + suffix + "'");
    base.resize(plus);
  }
  bool tree = false;
  if (base.rfind("p4-", 0) == 0) {
    tree = true;
    base = "p" + base.substr(3);
  }
  std::vector<Order> pf;
  o.race_smallest_rounds = 0;
  o.race_tree_direct = false;
  o.race_small_direct = -1;
  o.race_small_inputs = 16;
  o.race_end = SIZE_MAX;
  o.race_dedupe = base != "p0" || tree || s2 || topo16 || work || tie_cost || sub || fallback || cap || !escalate.empty();
  o.race_work_factor = work;
  o.race_tie_cost = tie_cost;
  o.race_sub = sub;
  o.race_fallback = fallback;
  o.race_fallback_all = fallback_all;
  o.race_cap = cap;
  o.race_escalate = escalate;
  for (size_t i = 1; i < escalate.size(); ++i)
    if (escalate[i].first <= escalate[i - 1].first) throw Error("race policy: escalation budgets must increase");
  if (base == "p0") pf = {Order::Dfs, Order::DfsSharedFirst, Order::Force};
  else if (base == "p1") pf = {Order::Sloan, Order::ForceSpan, Order::Topo};
  else if (base == "p2") {
    pf = {Order::Sloan, Order::ForceSpan, Order::Topo};
    o.race_smallest_rounds = 1;
  } else if (base == "p3") {
    pf = {Order::Sloan, Order::MinSpan};
    o.race_smallest_rounds = 1;
  } else if (base.rfind("pf:", 0) == 0) {  // explicit portfolio, first fit: pf:<order>,<order>,...
    std::string rest = base.substr(3);
    for (size_t at = 0; at <= rest.size();) {
      size_t comma = rest.find(',', at);
      if (comma == std::string::npos) comma = rest.size();
      Order x{};
      if (!PdagOptions::parse_order(rest.substr(at, comma - at), x))
        throw Error("race policy: unknown order '" + rest.substr(at, comma - at) + "'");
      pf.push_back(x);
      at = comma + 1;
    }
    o.race_dedupe = true;
  } else {
    throw Error("race policy: unknown policy '" + policy + "'");
  }
  if (s2) o.race_smallest_rounds = 2;
  if (tree) {
    pf.insert(pf.begin(), Order::Dfs);
    o.race_tree_direct = true;
  }
  if (topo16) {
    auto it = std::find(pf.begin(), pf.end(), Order::Topo);
    if (it == pf.end()) {  // used alone on small modules, not raced
      o.race_end = pf.size();
      it = pf.insert(pf.end(), Order::Topo);
    }
    o.race_small_direct = (int)(it - pf.begin());
  }
  o.pdag.portfolio = pf;
  o.pdag.order = pf[0];
}

Compiled compile(const Model& m, const Instance& in, const std::vector<std::string>& roots, const CompileOptions& opt_in) {
  t_retry_ms = t_retry_call_ms = 0;
  t_fallback_builds = 0;
  t_attempt = 0;
  g_engine_call_ms = g_engine_reset_ms = 0;
  CompileOptions opt = opt_in;
  if (const char* pol = std::getenv("FTA_RACE_POLICY"); pol && *pol && opt.pdag.auto_order) apply_race_policy(pol, opt);
  Compiled c = compile_portfolio(m, in, roots, opt);
  c.stats.retry_ms = t_retry_ms;
  c.stats.fallback_builds = t_fallback_builds;
  c.stats.retry_call_ms = t_retry_call_ms;
#ifdef VIBEFTA_ENGINE_CALL_TIMING
  if (c.stats.engine != "own") {
    c.stats.engine_call_ms = g_engine_call_ms;
    c.stats.engine_reset_ms = g_engine_reset_ms;
  }
#endif
  return c;
}

static Compiled compile_with(const Model& m, const Instance& in, const std::vector<std::string>& roots,
                             const CompileOptions& opt) {
  auto t_pdag = std::chrono::steady_clock::now();
  Pdag pdag = Pdag::build(m, in, roots, opt.pdag);
  double pdag_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_pdag).count();
  const auto& nodes = pdag.nodes();
  Compiled out;
  out.coherent = pdag.coherent();
  out.stats.pdag_gates_input = pdag.stats.gates_input;
  out.stats.pdag_gates = pdag.stats.gates;
  out.stats.pdag_vars = pdag.stats.vars;
  out.stats.modules = pdag.modules().size();
  out.stats.pdag_ms = pdag_ms;
  out.stats.p9_rewrites = pdag.stats.p9_rewrites;
  out.stats.p9_work = pdag.stats.p9_work;
  out.stats.p9_size = pdag.stats.p9_size;
  out.stats.p7_merges = pdag.stats.p7_merges;
  out.stats.p8_rewrites = pdag.stats.p8_rewrites;
  out.stats.order_ms = pdag.stats.order_ms;  // global orders (PDAG); module-local ones added below
  if (std::getenv("FTA_DEBUG")) std::fprintf(stderr, "p9 rewrites %zu, work %zu, pdag gates %zu, pdag %.1f ms\n", pdag.stats.p9_rewrites, pdag.stats.p9_work, pdag.stats.gates, pdag_ms);

  // Each module is compiled independently from a clean BDD manager state (Bdd::reset), so the
  // result is identical for any number of threads.
  struct Job {
    Circuit circuit;
    size_t chosen = 0;
    size_t peak = 0;
    bool failed = false;
    std::string error;
    std::vector<uint32_t> level_vars;  // input slot (of input_orders[chosen]) at each circuit level
    ReorderLog reorder;
    double ms = 0, freeze_ms = 0;      // diagnostics only
    ModuleClocks clk;                  // order selection, discarded race attempts, used build (diagnostics)
    size_t fallback_builds = 0;        // full-budget builds after the chosen order failed (diagnostics)
  };
  const size_t NM = pdag.modules().size();
  std::vector<Job> jobs(NM);
  const int attempt = t_attempt++;
  const char* study_path = std::getenv("FTA_DUMP_STUDY");
  if (study_path) study_write_modules(study_path, pdag, attempt, opt.pdag.optimize);
  // Generic over the BDD operations (OwnOps or EngineOps): the same algorithm for every engine.
  auto compile_module = [&](size_t mi, auto& ops) {
    const auto t_module = std::chrono::steady_clock::now();
    const Pdag::Module& mod = pdag.modules()[mi];
    Job& job = jobs[mi];
    const uint32_t nvars = (uint32_t)mod.inputs.size();
    // Deterministic per-module portfolio over variable orders (race_orders); then the order that
    // built the most gates gets the full budget alone. Progress is counted in gates, never in time,
    // so results are reproducible.
    using OpsT = std::remove_reference_t<decltype(ops)>;
    RaceKeep<OpsT> keep;
    const bool done = race_orders(ops, pdag, mi, opt, job.circuit, job.chosen, job.level_vars, job.reorder, job.freeze_ms,
                                  job.peak, &job.clk, &keep);
    if (!done) {
      // Phase 2F (race_fallback): if the chosen order exceeds the full budget, the next candidates of
      // the race's last round follow (fresh builds), before compile() drops P9. Phase 2G
      // (race_fallback_all): instead every other raced order, ranked as in the 1M round (gates built,
      // then the tie rules), each with the race's work limit (F x full budget cache lookups)
      std::vector<size_t> cands{job.chosen};
      if (opt.race_fallback)
        for (size_t k : opt.race_fallback_all ? keep.ranked_fresh : keep.ranked) {
          bool dup = false;
          for (size_t c : cands) dup = dup || pdag.input_order(mi, c) == pdag.input_order(mi, k);
          if (!dup) cands.push_back(k);
        }
      // Phase 2H (race_cap, suffix +cap<F>): every build of this list first runs with a work limit of
      // F x the lookups of the chosen order's race attempts (64K, 1M and escalation rounds); a build
      // stopped by that limit (not by the node budget) is deferred, and the deferred ones follow, in the
      // same order, as fresh builds without it (a +fba fallback keeps its own work limit). So a build that
      // would exceed the full budget after much work does not block the other candidates, and every order
      // tried without the cap is still tried. capped[ci]: entry ci runs with the cap.
      std::vector<uint8_t> capped(cands.size(), 0);
      uint64_t cap = 0;
      if constexpr (OpsT::kOwn)
        if (job.chosen < keep.lookups.size()) cap = opt.race_cap * keep.lookups[job.chosen];
      if (cap) std::fill(capped.begin(), capped.end(), 1);
      for (size_t ci = 0; ci < cands.size(); ++ci) {
        job.chosen = cands[ci];
        job.failed = false;
        const std::vector<uint32_t>& order = timed_order(pdag, mi, job.chosen, &job.clk);
        const auto t_build = std::chrono::steady_clock::now();
        size_t prog = 0;
        std::unique_ptr<ModuleBuild<OpsT>> mb;
        if constexpr (OpsT::kOwn) {
          KeptAttempt<OpsT>* kept = keep.find(job.chosen);
          if (kept) {
            // continue the chosen order's last race attempt with the full budget (its time and nodes
            // count as the used build, not as discarded race)
            std::swap(ops.bdd, *kept->mgr);
            ops.bdd.set_budget(opt.node_budget);
            ops.bdd.set_work_limit(capped[ci] ? work_counters(ops).second + cap : UINT64_MAX);
            mb = std::move(kept->build);
            job.clk.race -= kept->ms;
            job.clk.build += kept->ms;
            job.clk.race_created -= kept->created;
          }
        }
        keep.slots.clear();  // the other attempts' managers
        const auto w0 = work_counters(ops);
        try {
          if (!mb) {
            ops.reset(nvars, opt.node_budget);
            if constexpr (OpsT::kOwn) {
              uint64_t limit = UINT64_MAX;
              if (job.chosen != cands[0] && opt.race_fallback_all && opt.race_work_factor)
                limit = opt.race_work_factor * opt.node_budget;
              if (capped[ci]) limit = std::min(limit, cap);
              if (limit != UINT64_MAX) ops.bdd.set_work_limit(w0.second + limit);
            }
            mb = std::make_unique<ModuleBuild<OpsT>>(ops, pdag, mod, order, opt, &job.reorder);
          }
          mb->run(true, &prog);
          job.circuit = mb->finish(order, &job.level_vars, &job.freeze_ms);
        } catch (const BudgetExceeded& e) {
          job.failed = true;
          job.error = e.what();
        }
        mb.reset();
        const double ms = ms_since(t_build);
        const auto w1 = work_counters(ops);
        job.clk.created += w1.first - w0.first;
        job.clk.lookups += w1.second - w0.second;
        if (ci > 0) ++job.fallback_builds;
        // stopped by the cap (the work limit throws at cap + 1 lookups, before any other limit): try it
        // again later
        const bool hit_cap = job.failed && capped[ci] && w1.second - w0.second > cap;
        if (hit_cap) {
          cands.push_back(job.chosen);
          capped.push_back(0);
        }
        if (job.failed && ci + 1 < cands.size()) {  // a discarded attempt
          job.clk.race += ms;
          job.clk.race_created += w1.first - w0.first;
        } else {
          job.clk.build += ms;
        }
        if (g_race_debug)
          std::fprintf(stderr, "full m%zu in%zu g%zu k%zu %s prog %zu peak %zu created %llu lookups %llu circuit %zu %.2f ms\n",
                       mi, mod.inputs.size(), mod.gates.size(), job.chosen,
                       job.failed ? (hit_cap ? "CAP" : "FAIL") : "ok", prog, ops.peak(),
                       (unsigned long long)(w1.first - w0.first), (unsigned long long)(w1.second - w0.second),
                       (size_t)job.circuit.size(), ms);
        if (!job.failed) break;
      }
    }
    job.peak = std::max(job.peak, ops.peak());
    job.ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_module).count();
    if (study_path)
      study_write_result(study_path, pdag, attempt, mi, job.failed, job.chosen, job.circuit.size(), job.peak);
  };
  const auto t_bdd = std::chrono::steady_clock::now();
  const bool direct = opt.bdd_engine == "cudd-direct";
#ifdef VIBEFTA_ENGINE_CALL_TIMING
  const double calls_before_make = g_engine_call_ms;
  std::unique_ptr<BddEngine> engine;
  {
    CallClock c;  // library start-up (e.g. Lace workers, Sylvan tables) counts as library time
    engine = direct ? nullptr : make_bdd_engine(opt.bdd_engine, BddEngineOptions{opt.bdd_engine_threads, 0});
  }
  g_engine_reset_ms += g_engine_call_ms - calls_before_make;
#else
  std::unique_ptr<BddEngine> engine = direct ? nullptr : make_bdd_engine(opt.bdd_engine, BddEngineOptions{opt.bdd_engine_threads, 0});
#endif
  if (direct) {
#ifdef VIBEFTA_HAVE_CUDD
    // "cudd-direct" (docs/ENGINES.md): per module, the order race on the own package (64K and 1M
    // live nodes, as compile_module); then the final build of every module with the chosen order on
    // one CUDD manager, called directly. race_ms = the whole race (its result is not used).
    out.stats.engine = "cudd-direct";
    out.stats.engine_version = "3.0.0";
    Bdd bdd(opt.node_budget);
    OwnOps own{bdd};
    CuddOps cudd(opt.node_budget);
    for (size_t mi = 0; mi < NM && !(mi && jobs[mi - 1].failed); ++mi) {
      const auto t_module = std::chrono::steady_clock::now();
      const Pdag::Module& mod = pdag.modules()[mi];
      Job& job = jobs[mi];
      {
        Circuit unused;
        double fz = 0;
        size_t peak = 0;
        race_orders(own, pdag, mi, opt, unused, job.chosen, job.level_vars, job.reorder, fz, peak, nullptr,
                    static_cast<RaceKeep<OwnOps>*>(nullptr));
      }
      job.clk.race = ms_since(t_module);
      size_t prog = 0;
      try {
        job.circuit = build_module(cudd, pdag, mod, pdag.input_order(mi, job.chosen), &prog, opt, true, &job.level_vars,
                                   &job.reorder, &job.freeze_ms);
      } catch (const BudgetExceeded& e) {
        job.failed = true;
        job.error = e.what();
      }
      job.peak = std::max(bdd.peak_nodes(), cudd.peak());
      job.ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_module).count();
    }
#endif
  } else if (engine) {
    // external engine: modules one after another on one manager (reset between attempts)
    out.stats.engine = engine->name();
    out.stats.engine_version = engine->version();
    EngineOps ops{*engine};
    engine->run([&]() {
      for (size_t mi = 0; mi < NM; ++mi) {
        compile_module(mi, ops);
        if (jobs[mi].failed) break;
      }
      ops.reset(0, opt.node_budget);  // release the last module's nodes
    });
  } else if (const unsigned T = std::max(1u, std::min<unsigned>(opt.threads, (unsigned)NM)); T <= 1) {
    Bdd bdd(opt.node_budget);
    OwnOps ops{bdd};
    for (size_t mi = 0; mi < NM; ++mi) {
      compile_module(mi, ops);
      if (jobs[mi].failed) break;
    }
  } else {
    // largest modules first for load balance (the result does not depend on the schedule)
    std::vector<size_t> order(NM);
    for (size_t i = 0; i < NM; ++i) order[i] = i;
    std::stable_sort(order.begin(), order.end(), [&](size_t a, size_t b) {
      return pdag.modules()[a].gates.size() > pdag.modules()[b].gates.size();
    });
    std::atomic<size_t> next{0};
    std::atomic<bool> stop{false};
    std::vector<std::thread> pool;
    for (unsigned t = 0; t < T; ++t)
      pool.emplace_back([&]() {
        Bdd bdd(opt.node_budget);
        OwnOps ops{bdd};
        for (size_t k; !stop && (k = next++) < NM;) {
          compile_module(order[k], ops);
          if (jobs[order[k]].failed) stop = true;
        }
      });
    for (auto& th : pool) th.join();
  }
  out.stats.bdd_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_bdd).count();
  for (const Job& job : jobs) {
    out.stats.race_ms += job.clk.race;
    out.stats.race_call_ms += job.clk.race_call;
    out.stats.order_ms += job.clk.order;
    out.stats.build_ms += job.clk.build;
    out.stats.bdd_created += job.clk.created;
    out.stats.race_created += job.clk.race_created;
    out.stats.cache_lookups += job.clk.lookups;
    out.stats.freeze_ms += job.freeze_ms;
    out.stats.module_ms.push_back(job.ms);
    out.stats.module_order.push_back((uint32_t)job.chosen);
    t_fallback_builds += job.fallback_builds;  // over all attempts of compile() (also failed ones)
  }
  // Research hook (variable-order headroom study, docs/experiments): FTA_DUMP_MODULES=<file> appends
  // every module as a self-contained Boolean function with the portfolio orders and the outcome.
  // Format (text, one record per module):
  //   module <index> inputs <n> gates <g> outputs <o> status ok|failed|not_run chosen <k> circuit <nodes> peak <nodes>
  //   order <k> <n input indices, top variable first>        (one line per portfolio order)
  //   gate and|or|xor|atleast <k> <m> <lit_1> ... <lit_m>     (children before parents)
  //   output <lit>
  //   end
  // A literal is 2*ref + negated; ref < n is input ref, ref >= n is gate ref - n; ref = -1 is TRUE.
  if (const char* path = std::getenv("FTA_DUMP_MODULES")) {
    if (std::FILE* f = std::fopen(path, "a")) {
      for (size_t mi = 0; mi < NM; ++mi) {
        const Pdag::Module& mod = pdag.modules()[mi];
        const Job& job = jobs[mi];
        std::unordered_map<uint32_t, long> ref;  // node -> ref
        for (size_t i = 0; i < mod.inputs.size(); ++i) ref[mod.inputs[i]] = (long)i;
        for (size_t g = 0; g < mod.gates.size(); ++g) ref[mod.gates[g]] = (long)(mod.inputs.size() + g);
        auto lit = [&](Lit l) -> long {
          if (lit_node(l) == 0) return lit_neg(l) ? -3 : -2;  // constants (should not occur)
          auto it = ref.find(lit_node(l));
          return it == ref.end() ? -9 : 2 * it->second + (lit_neg(l) ? 1 : 0);
        };
        const char* status = job.failed ? "failed" : job.circuit.size() ? "ok" : "not_run";
        std::fprintf(f, "module %zu inputs %zu gates %zu outputs %zu status %s chosen %zu circuit %zu peak %zu\n", mi,
                     mod.inputs.size(), mod.gates.size(), mod.outputs.size(), status, job.chosen,
                     (size_t)job.circuit.size(), job.peak);
        for (size_t k = 0; k < mod.input_orders.size(); ++k) {
          std::unordered_map<uint32_t, size_t> pos;
          for (size_t i = 0; i < mod.inputs.size(); ++i) pos[mod.inputs[i]] = i;
          std::fprintf(f, "order %zu", k);
          for (uint32_t u : pdag.input_order(mi, k)) std::fprintf(f, " %zu", pos[u]);
          std::fprintf(f, "\n");
          // after dynamic reordering: the final order reached from the chosen one (sifting label)
          if (k == job.chosen && job.reorder.sifts && job.level_vars.size() == mod.inputs.size()) {
            std::fprintf(f, "sifted %zu", k);
            for (uint32_t s : job.level_vars) std::fprintf(f, " %zu", pos[mod.input_orders[k][s]]);
            std::fprintf(f, "\n");
          }
        }
        for (uint32_t gnode : mod.gates) {
          const auto& nd = nodes[gnode];
          const char* op = nd.kind == Pdag::And ? "and" : nd.kind == Pdag::Or ? "or" : nd.kind == Pdag::Xor ? "xor" : "atleast";
          std::fprintf(f, "gate %s %u %zu", op, nd.k, nd.args.size());
          for (Lit a : nd.args) std::fprintf(f, " %ld", lit(a));
          std::fprintf(f, "\n");
        }
        for (uint32_t o : mod.outputs) std::fprintf(f, "output %ld\n", lit(mk_lit(o)));
        std::fprintf(f, "end\n");
      }
      std::fclose(f);
    }
  }
  std::unordered_map<uint32_t, std::pair<uint32_t, uint32_t>> output_of;  // node -> (module, output)
  for (size_t mi = 0; mi < NM; ++mi) {
    Job& job = jobs[mi];
    out.stats.bdd_peak_nodes = std::max(out.stats.bdd_peak_nodes, job.peak);
    out.stats.reorderings += job.reorder.sifts;
    out.stats.reorder_swaps += job.reorder.swaps;
    if (job.failed) throw BudgetExceeded(job.error);
  }
  if (!opt.record_trace.empty()) {
    std::vector<size_t> chosen(NM);
    for (size_t mi = 0; mi < NM; ++mi) chosen[mi] = jobs[mi].chosen;
    std::vector<size_t> sizes(NM);
    for (size_t mi = 0; mi < NM; ++mi) sizes[mi] = jobs[mi].circuit.size();
    write_trace(opt.record_trace, pdag, in, chosen, sizes, opt);
  }
  for (size_t mi = 0; mi < NM; ++mi) {
    const Pdag::Module& mod = pdag.modules()[mi];
    Job& job = jobs[mi];
    Compiled::Mod cm;
    // circuit variables are BDD levels; level l holds input slot level_vars[l] of the chosen order
    const std::vector<uint32_t>& chosen = pdag.input_order(mi, job.chosen);
    if (job.level_vars.size() != chosen.size()) throw Error("internal: module variable order size mismatch");
    for (uint32_t s : job.level_vars) {
      const uint32_t u = chosen[s];
      ValueRef ref;
      if (nodes[u].kind == Pdag::Var) {
        ref.kind = ValueRef::Atom;
        ref.index = nodes[u].atom;
      } else {
        ref.kind = ValueRef::Module;
        ref.index = (uint32_t)pdag.module_of(u);
        ref.output = 0;
      }
      cm.inputs.push_back(ref);
    }
    cm.circuit = std::move(job.circuit);
    for (uint32_t k = 0; k < mod.outputs.size(); ++k) output_of[mod.outputs[k]] = {(uint32_t)mi, k};
    out.stats.circuit_nodes += cm.circuit.size();
    out.modules.push_back(std::move(cm));
  }
  auto ref_of = [&](Lit l) -> ValueRef {
    ValueRef r;
    if (l == kNoLit) return r;
    uint32_t u = lit_node(l);
    if (u == 0) {
      r.kind = ValueRef::Constant;
      r.constant_true = !lit_neg(l);
      return r;
    }
    r.negated = lit_neg(l);
    if (nodes[u].kind == Pdag::Var) {
      r.kind = ValueRef::Atom;
      r.index = nodes[u].atom;
      return r;
    }
    auto it = output_of.find(u);
    if (it == output_of.end()) throw Error("internal: observable node is not a module output");
    r.kind = ValueRef::Module;
    r.index = it->second.first;
    r.output = it->second.second;
    return r;
  };
  for (Lit l : pdag.roots()) out.roots.push_back(ref_of(l));
  out.gates.resize(m.gates.size());
  out.gate_known.assign(m.gates.size(), 0);
  for (size_t gi = 0; gi < m.gates.size(); ++gi) {
    Lit l = pdag.gate_lit(gi);
    if (l == kNoLit) continue;
    out.gates[gi] = ref_of(l);
    out.gate_known[gi] = 1;  }
  return out;
}

int lanes_for(const Compiled& c, int max_lanes, size_t bytes) {
  size_t n = 1;
  for (const auto& cm : c.modules) n = std::max(n, cm.circuit.size() + cm.inputs.size());
  const size_t w = bytes / (n * 2 * sizeof(double));
  return (int)std::max<size_t>(1, std::min<size_t>(w, (size_t)max_lanes));
}

Values evaluate(const Compiled& c, const std::vector<double>& p, const std::vector<double>& q, int W) {
  // per module: output values (P, Q) per output and lane
  std::vector<std::vector<double>> outP(c.modules.size()), outQ(c.modules.size());
  std::vector<double> P, Q, inP, inQ;
  for (size_t mi = 0; mi < c.modules.size(); ++mi) {
    const auto& cm = c.modules[mi];
    const Circuit& ci = cm.circuit;
    const size_t N = ci.size();
    // input slot values
    inP.assign(cm.inputs.size() * W, 0.0);
    inQ.assign(cm.inputs.size() * W, 0.0);
    for (size_t s = 0; s < cm.inputs.size(); ++s) {
      const ValueRef& r = cm.inputs[s];
      const double* sp = r.kind == ValueRef::Atom ? &p[(size_t)r.index * W] : &outP[r.index][(size_t)r.output * W];
      const double* sq = r.kind == ValueRef::Atom ? &q[(size_t)r.index * W] : &outQ[r.index][(size_t)r.output * W];
      for (int l = 0; l < W; ++l) {
        inP[s * W + l] = sp[l];
        inQ[s * W + l] = sq[l];
      }
    }
    P.assign(N * W, 0.0);
    Q.assign(N * W, 0.0);
    for (int l = 0; l < W; ++l) P[l] = 1.0;  // terminal ONE
    for (size_t i = 1; i < N; ++i) {
      const uint32_t v = ci.var[i], lo = ci.lo[i], hi = ci.hi[i];
      const double* px = &inP[(size_t)v * W];
      const double* qx = &inQ[(size_t)v * W];
      // complemented edge swaps (P, Q)
      const double* Ph = (hi & 1u) ? &Q[(size_t)(hi >> 1) * W] : &P[(size_t)(hi >> 1) * W];
      const double* Qh = (hi & 1u) ? &P[(size_t)(hi >> 1) * W] : &Q[(size_t)(hi >> 1) * W];
      const double* Pl = (lo & 1u) ? &Q[(size_t)(lo >> 1) * W] : &P[(size_t)(lo >> 1) * W];
      const double* Ql = (lo & 1u) ? &P[(size_t)(lo >> 1) * W] : &Q[(size_t)(lo >> 1) * W];
      double* Pi = &P[i * W];
      double* Qi = &Q[i * W];
      for (int l = 0; l < W; ++l) {
        Pi[l] = px[l] * Ph[l] + qx[l] * Pl[l];
        Qi[l] = px[l] * Qh[l] + qx[l] * Ql[l];
      }
    }
    outP[mi].assign(ci.outputs.size() * W, 0.0);
    outQ[mi].assign(ci.outputs.size() * W, 0.0);
    for (size_t k = 0; k < ci.outputs.size(); ++k) {
      uint32_t e = ci.outputs[k];
      const double* a = &P[(size_t)(e >> 1) * W];
      const double* b = &Q[(size_t)(e >> 1) * W];
      if (e & 1u) std::swap(a, b);
      for (int l = 0; l < W; ++l) {
        outP[mi][k * W + l] = a[l];
        outQ[mi][k * W + l] = b[l];
      }
    }
  }
  auto read = [&](const ValueRef& r, double* vp, double* vq) {
    for (int l = 0; l < W; ++l) {
      double a, b;
      switch (r.kind) {
        case ValueRef::Constant:
          a = r.constant_true ? 1.0 : 0.0;
          b = 1.0 - a;
          break;
        case ValueRef::Atom:
          a = p[(size_t)r.index * W + l];
          b = q[(size_t)r.index * W + l];
          break;
        case ValueRef::Module:
          a = outP[r.index][(size_t)r.output * W + l];
          b = outQ[r.index][(size_t)r.output * W + l];
          break;
      }
      if (r.negated && r.kind != ValueRef::Constant) std::swap(a, b);
      vp[l] = a;
      vq[l] = b;
    }
  };
  Values v;
  v.W = W;
  v.rootP.resize(c.roots.size() * W);
  v.rootQ.resize(c.roots.size() * W);
  for (size_t r = 0; r < c.roots.size(); ++r) read(c.roots[r], &v.rootP[r * W], &v.rootQ[r * W]);
  v.gateP.assign(c.gates.size() * W, std::numeric_limits<double>::quiet_NaN());
  v.gateQ.assign(c.gates.size() * W, std::numeric_limits<double>::quiet_NaN());
  for (size_t g = 0; g < c.gates.size(); ++g)
    if (c.gate_known[g]) read(c.gates[g], &v.gateP[g * W], &v.gateQ[g * W]);
  return v;
}

}  // namespace vibefta
