// VibeFTA — CUDD 3.0.0 engine (F. Somenzi, BSD-3-Clause). docs/ENGINES.md.
// Documented C API (cudd.h): Cudd_Init/Cudd_Quit per reset, Cudd_bddAnd/Or/Xor/Ite with Cudd_Ref
// and Cudd_RecursiveDeref, complement edges (then-child regular, as in VibeFTA). Dynamic reordering
// stays off (Cudd_AutodynDisable). Budget: Cudd_SetMaxLive (CUDD counts nodes in the unique table,
// dead ones included until its garbage collection); an operation over the limit returns NULL with
// CUDD_TOO_MANY_NODES and the adapter throws BudgetExceeded.
#include <climits>
#include <string>

#include "cudd.h"
#include "vibefta/bdd_engine.hpp"

namespace vibefta {

namespace {

class CuddEngine final : public BddEngine {
 public:
  ~CuddEngine() override {
    if (dd_) Cudd_Quit(dd_);
  }
  std::string name() const override { return "cudd"; }
  std::string version() const override { return "3.0.0"; }
  void reset(uint32_t num_vars, size_t budget) override {
    if (dd_) Cudd_Quit(dd_);
    dd_ = Cudd_Init(num_vars, 0, CUDD_UNIQUE_SLOTS, CUDD_CACHE_SLOTS, 0);
    if (!dd_) throw BudgetExceeded("CUDD: Cudd_Init failed");
    Cudd_AutodynDisable(dd_);
    budget_ = budget;
    Cudd_SetMaxLive(dd_, (unsigned)std::min<size_t>(budget, UINT_MAX));
    peak_ = 0;
  }
  Ref var(uint32_t v) override { return own(Cudd_bddIthVar(dd_, (int)v)); }
  Ref constant(bool value) override {
    DdNode* one = Cudd_ReadOne(dd_);
    return own(value ? one : Cudd_Not(one));
  }
  Ref copy(Ref f) override {
    Cudd_Ref(n(f));
    return f;
  }
  void release(Ref f) override { Cudd_RecursiveDeref(dd_, n(f)); }
  Ref Not(Ref f) override { return own(Cudd_Not(n(f))); }
  Ref And(Ref f, Ref g) override { return own(Cudd_bddAnd(dd_, n(f), n(g))); }
  Ref Or(Ref f, Ref g) override { return own(Cudd_bddOr(dd_, n(f), n(g))); }
  Ref Xor(Ref f, Ref g) override { return own(Cudd_bddXor(dd_, n(f), n(g))); }
  Ref Ite(Ref f, Ref g, Ref h) override { return own(Cudd_bddIte(dd_, n(f), n(g), n(h))); }
  uint32_t top_level(Ref f) override {
    DdNode* r = Cudd_Regular(n(f));
    if (Cudd_IsConstant(r)) return kTerminalLevel;
    return (uint32_t)Cudd_ReadPerm(dd_, (int)Cudd_NodeReadIndex(r));
  }
  int terminal(Ref f) override {
    DdNode* x = n(f);
    if (!Cudd_IsConstant(Cudd_Regular(x))) return -1;
    return x == Cudd_ReadOne(dd_) ? 1 : 0;
  }
  void cofactors(Ref f, Ref* f0, Ref* f1) override {
    DdNode* x = n(f);
    DdNode* r = Cudd_Regular(x);
    DdNode* t = Cudd_T(r);
    DdNode* e = Cudd_E(r);
    if (Cudd_IsComplement(x)) {
      t = Cudd_Not(t);
      e = Cudd_Not(e);
    }
    *f0 = (Ref)(uintptr_t)e;
    *f1 = (Ref)(uintptr_t)t;
  }
  size_t live_nodes() override { return dd_ ? (size_t)(Cudd_ReadKeys(dd_) - Cudd_ReadDead(dd_)) : 0; }
  size_t peak_nodes() override {
    if (dd_) peak_ = std::max(peak_, (size_t)Cudd_ReadPeakLiveNodeCount(dd_));
    return peak_;
  }

 private:
  static DdNode* n(Ref f) { return (DdNode*)(uintptr_t)f; }
  Ref own(DdNode* r) {
    if (!r) fail();
    Cudd_Ref(r);
    return (Ref)(uintptr_t)r;
  }
  [[noreturn]] void fail() {
    Cudd_ErrorType e = Cudd_ReadErrorCode(dd_);
    Cudd_ClearErrorCode(dd_);
    if (e == CUDD_TOO_MANY_NODES)
      throw BudgetExceeded("CUDD live-node budget of " + std::to_string(budget_) + " nodes exceeded");
    if (e == CUDD_MEMORY_OUT || e == CUDD_MAX_MEM_EXCEEDED) throw BudgetExceeded("CUDD out of memory");
    throw BudgetExceeded("CUDD operation failed (error code " + std::to_string((int)e) + ")");
  }
  DdManager* dd_ = nullptr;
  size_t budget_ = 0, peak_ = 0;
};

}  // namespace

std::unique_ptr<BddEngine> make_cudd_engine(const BddEngineOptions&) { return std::make_unique<CuddEngine>(); }

}  // namespace vibefta
