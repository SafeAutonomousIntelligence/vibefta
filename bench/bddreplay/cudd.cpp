// Replay driver: CUDD 3.0.0 (C API, cudd.h). docs/BDD_TRACES.md. Configs:
//   defaults  Cudd_Init(nvars, 0, CUDD_UNIQUE_SLOTS, CUDD_CACHE_SLOTS, 0)  (maxMemory 0 = CUDD
//             derives its targets from the physical memory)
//   equal     as bdd-benchmark: maxMemory = mem_mb in Cudd_Init, plus Cudd_SetMaxMemory(mem_mb) as a
//             hard limit (an operation returns NULL with CUDD_MAX_MEM_EXCEEDED -> "memory")
//   tuned     unique=<slots per subtable> cache=<initial cache slots>
// Reference counting: Cudd_Ref on every result, Cudd_RecursiveDeref at `free`; garbage collection
// and table/cache growth by CUDD's own policy; dynamic reordering disabled.
#include "trace.hpp"  // (first: cudd.h needs <cstdio>)
#include "cudd.h"

namespace {

struct G {
  DdManager* dd;
  bool terminal(DdNode* h) const { return Cudd_IsConstant(Cudd_Regular(h)); }
  bool value(DdNode* h) const { return h == Cudd_ReadOne(dd); }
  uint64_t key(DdNode* h) const { return (uint64_t)(uintptr_t)Cudd_Regular(h); }
  bool complemented(DdNode* h) const { return Cudd_IsComplement(h); }
  uint32_t level(DdNode* h) const { return (uint32_t)Cudd_ReadPerm(dd, (int)Cudd_NodeReadIndex(Cudd_Regular(h))); }
  DdNode* high(DdNode* h) const { return Cudd_T(Cudd_Regular(h)); }
  DdNode* low(DdNode* h) const { return Cudd_E(Cudd_Regular(h)); }
};

}  // namespace

int main(int argc, char** argv) {
  replay::Args args(argc, argv);
  const replay::Trace t = replay::load(args.trace);
  replay::Result res;
  res.lib = "cudd";
  res.config = args.str("config", "defaults");
  unsigned unique = CUDD_UNIQUE_SLOTS, cache = CUDD_CACHE_SLOTS;
  size_t maxmem = 0;
  if (res.config == "equal") maxmem = replay::memory_bytes(args);
  if (res.config == "tuned") {
    unique = (unsigned)args.num("unique", unique);
    cache = (unsigned)args.num("cache", cache);
    res.config += " unique=" + std::to_string(unique) + " cache=" + std::to_string(cache);
  }
  std::vector<DdNode*> val(t.nids, nullptr);

  auto c0 = replay::Clock::now();
  DdManager* dd = Cudd_Init(t.nvars, 0, unique, cache, maxmem);
  if (!dd) replay::die("Cudd_Init failed");
  Cudd_AutodynDisable(dd);
  if (maxmem) Cudd_SetMaxMemory(dd, maxmem);
  DdNode* one = Cudd_ReadOne(dd);
  DdNode* zero = Cudd_Not(one);
  auto c1 = replay::Clock::now();
  res.init_ms = replay::ms(c0, c1);
  for (const replay::Ins& x : t.ops) {
    DdNode* r;
    switch (x.op) {
      case replay::VAR: r = Cudd_bddIthVar(dd, (int)x.a); break;
      case replay::CONST: r = x.a ? one : zero; break;
      case replay::NOT: r = Cudd_Not(val[x.a]); break;
      case replay::AND: r = Cudd_bddAnd(dd, val[x.a], val[x.b]); break;
      case replay::OR: r = Cudd_bddOr(dd, val[x.a], val[x.b]); break;
      case replay::XOR: r = Cudd_bddXor(dd, val[x.a], val[x.b]); break;
      case replay::ITE: r = Cudd_bddIte(dd, val[x.a], val[x.b], val[x.c]); break;
      case replay::FREE: Cudd_RecursiveDeref(dd, val[x.a]); continue;
    }
    if (!r) {
      res.error = "memory";
      break;
    }
    Cudd_Ref(r);
    val[x.r] = r;
  }
  res.build_ms = replay::ms(c1, replay::Clock::now());
  res.peak_nodes = (uint64_t)Cudd_ReadPeakNodeCount(dd);
  if (res.error.empty()) {
    std::vector<std::vector<DdNode*>> outs(t.modules.size());
    for (size_t m = 0; m < t.modules.size(); ++m)
      for (uint32_t id : t.modules[m].outputs) outs[m].push_back(val[id]);
    G g{dd};
    replay::verify_and_report<G, DdNode*>(t, g, outs, true, res);
  }
  replay::print(res, t);
  return res.ok ? 0 : 1;
}
