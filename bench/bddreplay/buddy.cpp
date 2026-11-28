// Replay driver: BuDDy 2.4 (C API, bdd.h; maintained fork github.com/SSoelvsten/BuDDy). No
// complement edges: node counts are compared with the plain-ROBDD reference. docs/BDD_TRACES.md.
// Configs:
//   defaults  bdd_init(1000000, 10000), the values the BuDDy manual calls typical for large
//             examples; BuDDy's default growth (at most 50000 nodes per resize) and fixed caches
//   equal     as bdd-benchmark: a fixed node table and fixed caches filling mem_mb (24 B per node,
//             6 caches of 16 B entries; cache = nodes/64), bdd_setmaxincrease(0)
//   tuned     nodes=<initial table> ratio=<node table : cache entries>, plain doubling
// Reference counting: bdd_addref on every result, bdd_delref at `free`; BuDDy collects garbage
// when the free list runs out. Dynamic reordering off.
#include <setjmp.h>

#include "trace.hpp"

// BuDDy's C API (bdd.h, C part). bdd.h itself is not included because in C++ it replaces these
// functions by its C++ wrapper classes (bdd_init -> bdd_cpp_init, bddtrue -> a C++ object, ...).
extern "C" {
typedef int BDD;
typedef struct s_bddGbcStat bddGbcStat;
typedef void (*bddinthandler)(int);
typedef void (*bddgbchandler)(int, bddGbcStat*);
bddinthandler bdd_error_hook(bddinthandler);
bddgbchandler bdd_gbc_hook(bddgbchandler);
int bdd_init(int, int);
void bdd_done(void);
int bdd_setvarnum(int);
int bdd_setmaxincrease(int);
int bdd_getallocnum(void);
int bdd_setcacheratio(int);
int bdd_autoreorder(int);
int bdd_var2level(int);
int bdd_var(BDD);
BDD bdd_ithvar(int);
BDD bdd_low(BDD);
BDD bdd_high(BDD);
BDD bdd_addref(BDD);
BDD bdd_delref(BDD);
BDD bdd_not(BDD);
BDD bdd_apply(BDD, BDD, int);
BDD bdd_ite(BDD, BDD, BDD);
}
constexpr int bddop_and = 0, bddop_xor = 1, bddop_or = 2, BDD_REORDER_NONE = 0;
constexpr int BDD_MEMORY = -1, BDD_NODES = -11, BDD_NODENUM = -17;
constexpr BDD bddfalse = 0, bddtrue = 1;

namespace {

jmp_buf g_jmp;
int g_error = 0;
void on_error(int e) {
  g_error = e;
  longjmp(g_jmp, 1);
}

struct G {
  bool terminal(int h) const { return h < 2; }
  bool value(int h) const { return h == 1; }
  uint64_t key(int h) const { return (uint64_t)h; }
  bool complemented(int) const { return false; }
  uint32_t level(int h) const { return (uint32_t)bdd_var2level(bdd_var(h)); }
  int high(int h) const { return bdd_high(h); }
  int low(int h) const { return bdd_low(h); }
};

}  // namespace

int main(int argc, char** argv) {
  replay::Args args(argc, argv);
  const replay::Trace t = replay::load(args.trace);
  replay::Result res;
  res.lib = "buddy";
  res.config = args.str("config", "defaults");
  int nodes = 1000000, cache = 10000, ratio = 0, maxinc = -1;
  if (res.config == "equal") {
    const size_t mem = replay::memory_bytes(args);
    const size_t per64 = 24 * 64 + 16 * 6;  // 64 nodes + one entry in each of the 6 caches
    nodes = (int)std::min<size_t>((mem / per64) * 64, (size_t)INT32_MAX);
    cache = nodes / 64;
    maxinc = 0;
  } else if (res.config == "tuned") {
    nodes = (int)args.num("nodes", 1 << 20);
    ratio = (int)args.num("ratio", 1);
    cache = std::max(nodes / ratio, 1024);
    maxinc = INT32_MAX;
    res.config += " nodes=" + std::to_string(nodes) + " ratio=" + std::to_string(ratio);
  }
  std::vector<int> val(t.nids, 0);

  auto c0 = replay::Clock::now();
  if (bdd_init(nodes, cache) != 0) replay::die("bdd_init failed");
  bdd_error_hook(on_error);
  bdd_gbc_hook(nullptr);  // silent
  bdd_autoreorder(BDD_REORDER_NONE);
  if (ratio) bdd_setcacheratio(ratio);
  if (maxinc >= 0) bdd_setmaxincrease(maxinc);
  bdd_setvarnum((int)std::max<uint32_t>(t.nvars, 1));
  auto c1 = replay::Clock::now();
  res.init_ms = replay::ms(c0, c1);
  if (setjmp(g_jmp) == 0) {
    for (const replay::Ins& x : t.ops) {
      int r;
      switch (x.op) {
        case replay::VAR: r = bdd_ithvar((int)x.a); break;
        case replay::CONST: r = x.a ? bddtrue : bddfalse; break;
        case replay::NOT: r = bdd_not(val[x.a]); break;
        case replay::AND: r = bdd_apply(val[x.a], val[x.b], bddop_and); break;
        case replay::OR: r = bdd_apply(val[x.a], val[x.b], bddop_or); break;
        case replay::XOR: r = bdd_apply(val[x.a], val[x.b], bddop_xor); break;
        case replay::ITE: r = bdd_ite(val[x.a], val[x.b], val[x.c]); break;
        case replay::FREE: bdd_delref(val[x.a]); continue;
      }
      val[x.r] = bdd_addref(r);
    }
  } else {
    res.error = g_error == BDD_NODENUM || g_error == BDD_MEMORY || g_error == BDD_NODES ? "memory"
                                                                                       : "error " + std::to_string(g_error);
  }
  res.build_ms = replay::ms(c1, replay::Clock::now());
  res.extra = ",\"table_nodes\": " + std::to_string(bdd_getallocnum());
  if (res.error.empty()) {
    std::vector<std::vector<int>> outs(t.modules.size());
    for (size_t m = 0; m < t.modules.size(); ++m)
      for (uint32_t id : t.modules[m].outputs) outs[m].push_back(val[id]);
    G g;
    replay::verify_and_report<G, int>(t, g, outs, false, res);
  }
  replay::print(res, t);
  return res.ok ? 0 : 1;
}
