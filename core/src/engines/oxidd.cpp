// VibeFTA — OxiDD 0.13.0 engine (N. Husung et al., MIT OR Apache-2.0), BCDD = BDD with complement
// edges, C API of crate oxidd-ffi-c (capi.h). docs/ENGINES.md.
// A new manager per reset: oxidd_bcdd_manager_new(inner_node_capacity = budget, apply cache,
// threads). Budget: the inner-node capacity is a hard limit of the node store; an operation that
// runs out of nodes returns an invalid function and the adapter throws BudgetExceeded.
// Reference counts: OxiDD holds one reference per distinct handle; the adapter counts further
// copies itself, so that every handle still owned after a BudgetExceeded is released at reset().
#include <stdexcept>
#include <string>
#include <unordered_map>

#include "oxidd/capi.h"
#include "vibefta/bdd_engine.hpp"

using namespace oxidd::capi;

namespace vibefta {

namespace {

class OxiddEngine final : public BddEngine {
 public:
  explicit OxiddEngine(unsigned threads) : threads_(threads ? threads : 1) {}
  ~OxiddEngine() override { drop(); }
  std::string name() const override { return threads_ > 1 ? "oxidd-mt" + std::to_string(threads_) : "oxidd"; }
  std::string version() const override { return "0.13.0"; }
  void reset(uint32_t num_vars, size_t budget) override {
    drop();
    budget_ = std::max<size_t>(budget, 1024);
    // apply cache: half the node capacity (power of two), between 64K and 16M entries
    size_t cache = (size_t)1 << 16;
    while (cache < budget_ / 2 && cache < ((size_t)1 << 24)) cache <<= 1;
    mgr_ = oxidd_bcdd_manager_new(budget_, cache, threads_);
    if (num_vars) oxidd_bcdd_manager_add_vars(mgr_, num_vars);
    oxidd_bcdd_t t = oxidd_bcdd_true(mgr_);
    p_ = t._p;
    true_i_ = t._i;
    oxidd_bcdd_unref(t);
    peak_ = 0;
  }
  Ref var(uint32_t v) override { return own(oxidd_bcdd_var(mgr_, v)); }
  Ref constant(bool value) override { return own(value ? oxidd_bcdd_true(mgr_) : oxidd_bcdd_false(mgr_)); }
  Ref copy(Ref f) override {
    ++refs_.at(f);
    return f;
  }
  void release(Ref f) override {
    auto it = refs_.find(f);
    if (--it->second == 0) {
      oxidd_bcdd_unref(h(f));
      refs_.erase(it);
    }
  }
  Ref Not(Ref f) override { return own(oxidd_bcdd_not(h(f))); }
  Ref And(Ref f, Ref g) override { return own(oxidd_bcdd_and(h(f), h(g))); }
  Ref Or(Ref f, Ref g) override { return own(oxidd_bcdd_or(h(f), h(g))); }
  Ref Xor(Ref f, Ref g) override { return own(oxidd_bcdd_xor(h(f), h(g))); }
  Ref Ite(Ref f, Ref g, Ref x) override { return own(oxidd_bcdd_ite(h(f), h(g), h(x))); }
  uint32_t top_level(Ref f) override {
    oxidd_level_no_t l = oxidd_bcdd_node_level(h(f));
    return l == (oxidd_level_no_t)-1 ? kTerminalLevel : (uint32_t)l;
  }
  int terminal(Ref f) override {
    if (oxidd_bcdd_node_level(h(f)) != (oxidd_level_no_t)-1) return -1;
    return f == true_i_ ? 1 : 0;
  }
  void cofactors(Ref f, Ref* f0, Ref* f1) override {
    oxidd_bcdd_pair_t c = oxidd_bcdd_cofactors(h(f));
    *f1 = c.first._i;
    *f0 = c.second._i;
    oxidd_bcdd_unref(c.first);  // the nodes stay alive: f holds them
    oxidd_bcdd_unref(c.second);
  }
  size_t live_nodes() override { return mgr_._p ? oxidd_bcdd_manager_num_inner_nodes(mgr_) : 0; }
  size_t peak_nodes() override { return std::max(peak_, live_nodes()); }

 private:
  oxidd_bcdd_t h(Ref f) const { return oxidd_bcdd_t{p_, (size_t)f}; }
  Ref own(oxidd_bcdd_t r) {
    if (!r._p) throw BudgetExceeded("OxiDD node capacity of " + std::to_string(budget_) + " nodes exceeded");
    if (r._p != p_) throw std::logic_error("OxiDD: unexpected function handle (manager pointer differs)");
    auto [it, inserted] = refs_.try_emplace(r._i, 1);
    if (!inserted) {
      ++it->second;
      oxidd_bcdd_unref(r);  // one OxiDD reference per distinct handle
    }
    if ((++ops_ & 1023) == 0) peak_ = std::max(peak_, oxidd_bcdd_manager_num_inner_nodes(mgr_));
    return r._i;
  }
  void drop() {
    for (auto& kv : refs_) oxidd_bcdd_unref(h(kv.first));
    refs_.clear();
    if (mgr_._p) oxidd_bcdd_manager_unref(mgr_);
    mgr_._p = nullptr;
  }
  unsigned threads_;
  oxidd_bcdd_manager_t mgr_{nullptr};
  const void* p_ = nullptr;
  size_t true_i_ = 0, budget_ = 0, peak_ = 0, ops_ = 0;
  std::unordered_map<Ref, uint32_t> refs_;
};

}  // namespace

std::unique_ptr<BddEngine> make_oxidd_engine(const BddEngineOptions& opt) {
  return std::make_unique<OxiddEngine>(opt.threads);
}

}  // namespace vibefta
