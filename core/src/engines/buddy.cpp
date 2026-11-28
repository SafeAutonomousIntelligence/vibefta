// VibeFTA — BuDDy 2.4 engine (J. Lind-Nielsen; BuDDy licence: permissive, notice kept; maintained
// fork github.com/SSoelvsten/BuDDy). docs/ENGINES.md.
// Documented C API through buddy_shim.c: bdd_init/bdd_done per reset, bdd_apply/bdd_ite/bdd_not
// with bdd_addref/bdd_delref. No complement edges (the freeze converts to VibeFTA's canonical
// form). Budget: bdd_setmaxnodenum (the node table, which BuDDy only grows after a garbage
// collection left too few free nodes); BDD_NODENUM aborts the operation and the adapter throws
// BudgetExceeded. Global state: one BuDDy instance per process.
#include <string>

#include "vibefta/bdd_engine.hpp"

extern "C" {
int vibefta_buddy_init(int nodes, int cache, int maxnodes, int nvars);
void vibefta_buddy_done(void);
int vibefta_buddy_error(void);
const char* vibefta_buddy_errstring(int e);
int vibefta_buddy_true(void);
int vibefta_buddy_false(void);
int vibefta_buddy_ithvar(int v);
int vibefta_buddy_not(int f);
int vibefta_buddy_and(int f, int g);
int vibefta_buddy_or(int f, int g);
int vibefta_buddy_xor(int f, int g);
int vibefta_buddy_ite(int f, int g, int h);
void vibefta_buddy_addref(int f);
void vibefta_buddy_delref(int f);
int vibefta_buddy_level(int f);
int vibefta_buddy_low(int f);
int vibefta_buddy_high(int f);
int vibefta_buddy_nodenum(void);
}

namespace vibefta {

namespace {

class BuddyEngine final : public BddEngine {
 public:
  ~BuddyEngine() override { vibefta_buddy_done(); }
  std::string name() const override { return "buddy"; }
  std::string version() const override { return "2.4 (SSoelvsten/BuDDy 5aca063)"; }
  void reset(uint32_t num_vars, size_t budget) override {
    budget_ = std::min<size_t>(budget, (size_t)1 << 30);
    const int init = (int)std::min<size_t>(budget_ / 2, (size_t)1 << 16);
    if (int rc = vibefta_buddy_init(init, std::max(init, 1024), (int)budget_, (int)num_vars))
      throw BudgetExceeded(std::string("BuDDy: initialisation failed: ") + vibefta_buddy_errstring(rc));
    peak_ = 0;
  }
  Ref var(uint32_t v) override { return own(vibefta_buddy_ithvar((int)v)); }
  Ref constant(bool value) override { return value ? (Ref)vibefta_buddy_true() : (Ref)vibefta_buddy_false(); }
  Ref copy(Ref f) override {
    vibefta_buddy_addref((int)f);
    return f;
  }
  void release(Ref f) override { vibefta_buddy_delref((int)f); }
  Ref Not(Ref f) override { return own(vibefta_buddy_not((int)f)); }
  Ref And(Ref f, Ref g) override { return own(vibefta_buddy_and((int)f, (int)g)); }
  Ref Or(Ref f, Ref g) override { return own(vibefta_buddy_or((int)f, (int)g)); }
  Ref Xor(Ref f, Ref g) override { return own(vibefta_buddy_xor((int)f, (int)g)); }
  Ref Ite(Ref f, Ref g, Ref h) override { return own(vibefta_buddy_ite((int)f, (int)g, (int)h)); }
  uint32_t top_level(Ref f) override { return f < 2 ? kTerminalLevel : (uint32_t)vibefta_buddy_level((int)f); }
  int terminal(Ref f) override { return f < 2 ? (int)f : -1; }  // bddfalse = 0, bddtrue = 1
  void cofactors(Ref f, Ref* f0, Ref* f1) override {
    *f0 = (Ref)vibefta_buddy_low((int)f);
    *f1 = (Ref)vibefta_buddy_high((int)f);
  }
  size_t live_nodes() override { return (size_t)vibefta_buddy_nodenum(); }
  size_t peak_nodes() override { return std::max(peak_, live_nodes()); }

 private:
  Ref own(int r) {
    if (int e = vibefta_buddy_error()) {
      if (e == -17 /* BDD_NODENUM */ || e == -1 /* BDD_MEMORY */)
        throw BudgetExceeded("BuDDy node budget of " + std::to_string(budget_) + " nodes exceeded");
      throw BudgetExceeded(std::string("BuDDy error: ") + vibefta_buddy_errstring(e));
    }
    vibefta_buddy_addref(r);
    size_t live = (size_t)vibefta_buddy_nodenum();
    if (live > peak_) peak_ = live;
    return (Ref)(uint32_t)r;
  }
  size_t budget_ = 0, peak_ = 0;
};

}  // namespace

std::unique_ptr<BddEngine> make_buddy_engine(const BddEngineOptions&) { return std::make_unique<BuddyEngine>(); }

}  // namespace vibefta
