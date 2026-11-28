// VibeFTA — Sylvan 1.9.4 engine (T. van Dijk, Apache-2.0) on Lace 1.5.3 (Apache-2.0). docs/ENGINES.md.
// One Sylvan instance per process (global tables); `threads` Lace workers (default 1). The module
// builds run inside a Lace task (run()). Complement edges with Sylvan's own normal form (regular
// low edge); the freeze converts to VibeFTA's form.
// Budget: Sylvan has no node limit. Its unique table only grows after a garbage collection that
// found more than half of it live; the adapter records the live count of every collection and
// throws BudgetExceeded after the operation during which a collection found more live nodes than
// the budget. reset() collects garbage and sets the table to about twice min(budget, 1M) nodes, so
// small race budgets are detected early. The check is therefore coarser than in the other engines
// (an operation always completes; tables are capped at 2^27 nodes and 2^25 cache entries).
#include <exception>
#include <string>
#include <unordered_map>

#include "vibefta/bdd_engine.hpp"

extern "C" {
typedef void (*vibefta_fn)(void*);
void vibefta_sylvan_start(unsigned workers, size_t table_min, size_t table_max, size_t cache_min, size_t cache_max);
void vibefta_sylvan_run(vibefta_fn fn, void* ctx);
void vibefta_sylvan_resize(size_t table, size_t cache);
size_t vibefta_sylvan_live_after_gc(void);
uint64_t vibefta_sylvan_gc_count(void);
size_t vibefta_sylvan_filled(void);
uint64_t vibefta_sylvan_true(void);
uint64_t vibefta_sylvan_false(void);
uint64_t vibefta_sylvan_ithvar(uint32_t v);
uint64_t vibefta_sylvan_not(uint64_t f);
uint64_t vibefta_sylvan_and(uint64_t f, uint64_t g);
uint64_t vibefta_sylvan_or(uint64_t f, uint64_t g);
uint64_t vibefta_sylvan_xor(uint64_t f, uint64_t g);
uint64_t vibefta_sylvan_ite(uint64_t f, uint64_t g, uint64_t h);
uint32_t vibefta_sylvan_var(uint64_t f);
uint64_t vibefta_sylvan_low(uint64_t f);
uint64_t vibefta_sylvan_high(uint64_t f);
}

namespace vibefta {

namespace {

constexpr size_t kTableMax = (size_t)1 << 27, kCacheMax = (size_t)1 << 25;

class SylvanEngine;
SylvanEngine* g_engine = nullptr;  // Sylvan is a process-wide singleton
unsigned g_workers = 0;
std::vector<uint64_t> g_roots;

class SylvanEngine final : public BddEngine {
 public:
  explicit SylvanEngine(unsigned threads) {
    if (g_engine) throw std::logic_error("Sylvan: only one engine per process");
    const unsigned w = threads ? threads : 1;
    if (!g_workers) {
      vibefta_sylvan_start(w, (size_t)1 << 16, kTableMax, (size_t)1 << 15, kCacheMax);
      g_workers = w;
    } else if (g_workers != w) {
      throw std::logic_error("Sylvan: the number of workers is fixed per process");
    }
    g_engine = this;
  }
  ~SylvanEngine() override {
    refs_.clear();
    g_engine = nullptr;
  }
  std::string name() const override { return g_workers > 1 ? "sylvan-mt" + std::to_string(g_workers) : "sylvan"; }
  std::string version() const override { return "1.9.4 (Lace 1.5.3)"; }
  void run(const std::function<void()>& work) override {
    struct Ctx {
      const std::function<void()>* work;
      std::exception_ptr error;
    } ctx{&work, nullptr};
    vibefta_sylvan_run(
        [](void* p) {
          Ctx* c = static_cast<Ctx*>(p);
          try {
            (*c->work)();
          } catch (...) {
            c->error = std::current_exception();
          }
        },
        &ctx);
    if (ctx.error) std::rethrow_exception(ctx.error);
  }
  void reset(uint32_t /*num_vars*/, size_t budget) override {
    refs_.clear();
    budget_ = budget;
    size_t t = (size_t)1 << 16;
    while (t < 2 * std::min<size_t>(budget, (size_t)1 << 20)) t <<= 1;
    vibefta_sylvan_resize(t, t / 2);
    gc_seen_ = vibefta_sylvan_gc_count();
    peak_ = 0;
  }
  Ref var(uint32_t v) override { return own(vibefta_sylvan_ithvar(v)); }
  Ref constant(bool value) override { return own(value ? vibefta_sylvan_true() : vibefta_sylvan_false()); }
  Ref copy(Ref f) override {
    ++refs_[f];
    return f;
  }
  void release(Ref f) override {
    auto it = refs_.find(f);
    if (--it->second == 0) refs_.erase(it);
  }
  Ref Not(Ref f) override { return own(vibefta_sylvan_not(f)); }
  Ref And(Ref f, Ref g) override { return own(vibefta_sylvan_and(f, g)); }
  Ref Or(Ref f, Ref g) override { return own(vibefta_sylvan_or(f, g)); }
  Ref Xor(Ref f, Ref g) override { return own(vibefta_sylvan_xor(f, g)); }
  Ref Ite(Ref f, Ref g, Ref h) override { return own(vibefta_sylvan_ite(f, g, h)); }
  uint32_t top_level(Ref f) override { return terminal(f) >= 0 ? kTerminalLevel : vibefta_sylvan_var(f); }
  int terminal(Ref f) override {
    if (f == vibefta_sylvan_true()) return 1;
    if (f == vibefta_sylvan_false()) return 0;
    return -1;
  }
  void cofactors(Ref f, Ref* f0, Ref* f1) override {
    *f0 = vibefta_sylvan_low(f);
    *f1 = vibefta_sylvan_high(f);
  }
  /// Nodes in the table (live and not yet collected garbage); O(table size).
  size_t live_nodes() override { return vibefta_sylvan_filled(); }
  size_t peak_nodes() override { return std::max(peak_, live_nodes()); }

  const std::unordered_map<Ref, uint32_t>& refs() const { return refs_; }

 private:
  Ref own(uint64_t r) {
    ++refs_[r];
    const uint64_t gcs = vibefta_sylvan_gc_count();
    if (gcs != gc_seen_) {
      gc_seen_ = gcs;
      const size_t live = vibefta_sylvan_live_after_gc();
      peak_ = std::max(peak_, live);
      if (live > budget_)
        throw BudgetExceeded("Sylvan live-node budget of " + std::to_string(budget_) + " nodes exceeded (" +
                             std::to_string(live) + " live at garbage collection)");
    }
    return r;
  }
  std::unordered_map<Ref, uint32_t> refs_;
  size_t budget_ = 0, peak_ = 0;
  uint64_t gc_seen_ = 0;
};

}  // namespace

std::unique_ptr<BddEngine> make_sylvan_engine(const BddEngineOptions& opt) {
  return std::make_unique<SylvanEngine>(opt.threads);
}

}  // namespace vibefta

extern "C" const uint64_t* vibefta_sylvan_roots(size_t* n) {
  vibefta::g_roots.clear();
  if (vibefta::g_engine)
    for (auto& kv : vibefta::g_engine->refs()) vibefta::g_roots.push_back(kv.first);
  *n = vibefta::g_roots.size();
  return vibefta::g_roots.data();
}
