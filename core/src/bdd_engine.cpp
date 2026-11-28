// VibeFTA — BDD engine factory and "own-iface" (VibeFTA's own package behind the BddEngine
// interface; tests the generic engine code path without external libraries). docs/ENGINES.md.
#include "vibefta/bdd_engine.hpp"

#include <stdexcept>
#include <unordered_map>

#include "vibefta/version.hpp"

namespace vibefta {

#ifdef VIBEFTA_HAVE_CUDD
std::unique_ptr<BddEngine> make_cudd_engine(const BddEngineOptions&);
#endif
#ifdef VIBEFTA_HAVE_SYLVAN
std::unique_ptr<BddEngine> make_sylvan_engine(const BddEngineOptions&);
#endif
#ifdef VIBEFTA_HAVE_OXIDD
std::unique_ptr<BddEngine> make_oxidd_engine(const BddEngineOptions&);
#endif
#ifdef VIBEFTA_HAVE_BUDDY
std::unique_ptr<BddEngine> make_buddy_engine(const BddEngineOptions&);
#endif

namespace {

/// VibeFTA's package with reference counts kept in a side table (roots for its mark & sweep GC).
class OwnIfaceEngine final : public BddEngine {
 public:
  std::string name() const override { return "own-iface"; }
  std::string version() const override { return kVersion; }
  void reset(uint32_t num_vars, size_t budget) override {
    bdd_.set_budget(budget);
    bdd_.reset();
    refs_.clear();
    peak_ = 0;
    (void)num_vars;
  }
  Ref var(uint32_t v) override { return own(bdd_.var(v)); }
  Ref constant(bool value) override { return value ? Bdd::ONE : Bdd::ZERO; }
  Ref copy(Ref f) override { return own((Bdd::Edge)f); }
  void release(Ref f) override {
    if ((f >> 1) == 0) return;
    auto it = refs_.find((Bdd::Edge)f);
    if (it == refs_.end()) throw std::logic_error("own-iface: release of an unowned handle");
    if (--it->second == 0) refs_.erase(it);
  }
  Ref Not(Ref f) override { return own((Bdd::Edge)f ^ 1u); }
  Ref And(Ref f, Ref g) override { return op(bdd_.And((Bdd::Edge)f, (Bdd::Edge)g)); }
  Ref Or(Ref f, Ref g) override { return op(bdd_.Or((Bdd::Edge)f, (Bdd::Edge)g)); }
  Ref Xor(Ref f, Ref g) override { return op(bdd_.Xor((Bdd::Edge)f, (Bdd::Edge)g)); }
  Ref Ite(Ref f, Ref g, Ref h) override { return op(bdd_.Ite((Bdd::Edge)f, (Bdd::Edge)g, (Bdd::Edge)h)); }
  uint32_t top_level(Ref f) override { return bdd_.level((Bdd::Edge)f); }
  int terminal(Ref f) override { return (f >> 1) ? -1 : (f & 1u) ? 0 : 1; }
  void cofactors(Ref f, Ref* f0, Ref* f1) override {
    const Bdd::Node& n = bdd_.node((uint32_t)(f >> 1));
    *f0 = n.lo ^ (f & 1u);
    *f1 = n.hi ^ (f & 1u);
  }
  size_t live_nodes() override { return bdd_.live_nodes(); }
  size_t peak_nodes() override { return std::max(peak_, bdd_.live_nodes()); }

 private:
  Ref own(Bdd::Edge e) {
    if (e >> 1) ++refs_[e];
    return e;
  }
  Ref op(Bdd::Edge r) {
    own(r);
    peak_ = std::max(peak_, bdd_.live_nodes());
    if (bdd_.gc_due()) {
      roots_.clear();
      for (auto& kv : refs_) roots_.push_back(kv.first);
      bdd_.maybe_gc(roots_);
    }
    return r;
  }
  Bdd bdd_;
  std::unordered_map<Bdd::Edge, uint32_t> refs_;
  std::vector<Bdd::Edge> roots_;
  size_t peak_ = 0;
};

}  // namespace

std::vector<std::string> bdd_engine_names() {
  std::vector<std::string> v{"own", "own-iface"};
#ifdef VIBEFTA_HAVE_CUDD
  v.push_back("cudd");
  v.push_back("cudd-direct");  // research option: race on own, final builds on CUDD (circuit.cpp)
#endif
#ifdef VIBEFTA_HAVE_SYLVAN
  v.push_back("sylvan");
#endif
#ifdef VIBEFTA_HAVE_OXIDD
  v.push_back("oxidd");
#endif
#ifdef VIBEFTA_HAVE_BUDDY
  v.push_back("buddy");
#endif
  return v;
}

std::unique_ptr<BddEngine> make_bdd_engine(const std::string& name, const BddEngineOptions& opt) {
  if (name.empty() || name == "own") return nullptr;
  if (name == "own-iface") return std::make_unique<OwnIfaceEngine>();
#ifdef VIBEFTA_HAVE_CUDD
  if (name == "cudd") return make_cudd_engine(opt);
#endif
#ifdef VIBEFTA_HAVE_SYLVAN
  if (name == "sylvan") return make_sylvan_engine(opt);
#endif
#ifdef VIBEFTA_HAVE_OXIDD
  if (name == "oxidd") return make_oxidd_engine(opt);
#endif
#ifdef VIBEFTA_HAVE_BUDDY
  if (name == "buddy") return make_buddy_engine(opt);
#endif
  (void)opt;
  throw std::invalid_argument("BDD engine '" + name + "' is not available in this build (available: own, own-iface" +
                              std::string(
#ifdef VIBEFTA_HAVE_CUDD
                                  ", cudd"
#endif
#ifdef VIBEFTA_HAVE_SYLVAN
                                  ", sylvan"
#endif
#ifdef VIBEFTA_HAVE_OXIDD
                                  ", oxidd"
#endif
#ifdef VIBEFTA_HAVE_BUDDY
                                  ", buddy"
#endif
                                  ) +
                              ")");
}

}  // namespace vibefta
