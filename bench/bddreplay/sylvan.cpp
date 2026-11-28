// Replay driver: Sylvan 1.9.4 on Lace 1.5.3 (C API; the timed loop is in sylvan_ops.c, inside one
// Lace task). docs/BDD_TRACES.md. Configs (workers=<n>, default 1):
//   defaults  sylvan_set_sizes(2^22, 2^26, 2^22, 2^26): the sizes of Sylvan's examples/simple.cpp
//   equal     as bdd-benchmark: sylvan_set_limits(mem_mb, 1, doublings) with the initial table of
//             about 1 MiB and doublings up to the cap (table : cache = 2 : 1)
//   tuned     ratio=<table_ratio> initial=<initial_ratio> for sylvan_set_limits(mem_mb, ...)
// Garbage collection and table growth by Sylvan's default policy (double when > 1/2 full after GC).
#include "trace.hpp"

extern "C" {
void vb_sylvan_start(unsigned workers, size_t dqsize, int use_limits, size_t a, size_t b, size_t c, size_t d);
void vb_sylvan_stop(void);
void vb_sylvan_replay(const void* ops, size_t n, uint64_t* val);
uint64_t vb_sylvan_true(void);
uint64_t vb_sylvan_false(void);
uint32_t vb_sylvan_var(uint64_t f);
uint64_t vb_sylvan_low(uint64_t f);
uint64_t vb_sylvan_high(uint64_t f);
uint64_t vb_sylvan_complement(void);
size_t vb_sylvan_table_size(void);
}

namespace {

uint64_t g_mark = 0, g_true = 0;
struct G {
  bool terminal(uint64_t h) const { return (h & ~g_mark) == (g_true & ~g_mark); }
  bool value(uint64_t h) const { return h == g_true; }
  uint64_t key(uint64_t h) const { return h & ~g_mark; }
  bool complemented(uint64_t h) const { return (h & g_mark) != 0; }
  uint32_t level(uint64_t h) const { return vb_sylvan_var(h & ~g_mark); }
  uint64_t high(uint64_t h) const { return vb_sylvan_high(h & ~g_mark); }
  uint64_t low(uint64_t h) const { return vb_sylvan_low(h & ~g_mark); }
};

int ilog2(size_t x) {
  int l = 0;
  while (x >>= 1) ++l;
  return l;
}

}  // namespace

int main(int argc, char** argv) {
  static_assert(sizeof(replay::Ins) == 20, "replay::Ins layout must match vb_ins in sylvan_ops.c");
  replay::Args args(argc, argv);
  const replay::Trace t = replay::load(args.trace);
  replay::Result res;
  res.lib = "sylvan";
  res.config = args.str("config", "defaults");
  const unsigned workers = (unsigned)args.num("workers", 1);
  if (workers > 1) res.lib += "-mt" + std::to_string(workers);
  const size_t mem = replay::memory_bytes(args);
  int use_limits = 1;
  size_t a = mem, b = 1, c = 0, d = 0;
  if (res.config == "defaults") {
    use_limits = 0;
    a = (size_t)1 << 22, b = (size_t)1 << 26, c = (size_t)1 << 22, d = (size_t)1 << 26;
  } else if (res.config == "equal") {
    // bdd-benchmark (src/sylvan/adapter.h): table : cache = 2 : 1, start at ~1 MiB of tables
    const int entry_log = ilog2(2 * 24 + 36) + 1;
    const int start_log = ilog2((size_t)1 << 20) - entry_log, final_log = ilog2(mem) - entry_log;
    b = 1;
    c = (size_t)std::max(final_log - start_log, 0);
  } else if (res.config == "tuned") {
    b = (size_t)args.num("ratio", 1);
    c = (size_t)args.num("initial", 0);
    res.config += " ratio=" + std::to_string(b) + " initial=" + std::to_string(c);
  }
  std::vector<uint64_t> val(t.nids, 0);

  auto c0 = replay::Clock::now();
  vb_sylvan_start(workers, 0, use_limits, a, b, c, d);
  g_mark = vb_sylvan_complement();
  g_true = vb_sylvan_true();
  auto c1 = replay::Clock::now();
  res.init_ms = replay::ms(c0, c1);
  vb_sylvan_replay(t.ops.data(), t.ops.size(), val.data());
  res.build_ms = replay::ms(c1, replay::Clock::now());
  res.extra = ",\"table_nodes\": " + std::to_string(vb_sylvan_table_size());
  std::vector<std::vector<uint64_t>> outs(t.modules.size());
  for (size_t m = 0; m < t.modules.size(); ++m)
    for (uint32_t id : t.modules[m].outputs) outs[m].push_back(val[id]);
  G g;
  replay::verify_and_report<G, uint64_t>(t, g, outs, true, res);
  replay::print(res, t);
  vb_sylvan_stop();
  return res.ok ? 0 : 1;
}
