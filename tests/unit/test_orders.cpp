// Static variable orders: every order is a permutation of the module inputs, deterministic, and
// gives the same probability (the oracle differential tests check the values on random models).
#include <algorithm>
#include <cmath>
#include <map>

#include "doctest.h"
#include "vibefta/analysis.hpp"
#include "vibefta/instance.hpp"
#include "vibefta/io.hpp"
#include "vibefta/pdag.hpp"

using namespace vibefta;

namespace {
Model load_aralia(const char* name) {
  auto r = io::load_file(std::string(FTA_SOURCE_DIR) + "/tests/models/aralia/" + name + ".xml");
  REQUIRE(r.ok());
  return r.model;
}
}  // namespace

TEST_CASE("variable orders: names round trip") {
  for (auto o : PdagOptions::all_orders()) {
    PdagOptions::Order back{};
    REQUIRE(PdagOptions::parse_order(PdagOptions::order_name(o), back));
    CHECK(back == o);
  }
  PdagOptions::Order x{};
  CHECK_FALSE(PdagOptions::parse_order("random", x));
}

TEST_CASE("variable orders: permutations of the module inputs, deterministic, same probability") {
  for (const char* tree : {"isp9603", "das9201", "baobab1", "edf9201"}) {
    Model m = load_aralia(tree);
    Instance in = Instance::build(m);
    PdagOptions all;
    all.portfolio = PdagOptions::all_orders();  // racing every order: one portfolio entry per order
    Pdag p = Pdag::build(m, in, m.top_events(), all);
    Pdag p2 = Pdag::build(m, in, m.top_events(), all);
    REQUIRE(p.modules().size() == p2.modules().size());
    for (size_t mi = 0; mi < p.modules().size(); ++mi) {
      const auto& mod = p.modules()[mi];
      REQUIRE(mod.input_orders.size() == PdagOptions::all_orders().size());
      CHECK(p.input_order(mi, 0) == mod.inputs);
      std::vector<uint32_t> ref = mod.inputs;
      std::sort(ref.begin(), ref.end());
      for (size_t k = 0; k < mod.input_orders.size(); ++k) {
        std::vector<uint32_t> s = p.input_order(mi, k);
        std::sort(s.begin(), s.end());
        CHECK(s == ref);
        CHECK(p.input_order(mi, k) == p2.input_order(mi, k));
      }
    }
    double p_ref = NAN;
    for (auto o : PdagOptions::all_orders()) {
      AnalysisOptions opt;
      opt.compile.pdag.auto_order = false;
      opt.compile.pdag.order = o;
      Report rep = analyze(m, opt);
      REQUIRE(rep.tops.size() == 1);
      if (std::isnan(p_ref)) p_ref = rep.tops[0].P;
      CHECK(std::abs(rep.tops[0].P - p_ref) <= 1e-12 * p_ref);
    }
  }
}

TEST_CASE("Sloan-based orders (Phase B6): rsloan is sloan reversed; read-once AND/OR modules use the canonical dfs") {
  using O = PdagOptions::Order;
  size_t read_once = 0;
  for (const char* tree : {"isp9603", "das9201", "baobab1", "edf9201", "chinese", "das9601"}) {
    Model m = load_aralia(tree);
    Instance in = Instance::build(m);
    PdagOptions opt;
    opt.order = O::Sloan;
    opt.portfolio = {O::Sloan, O::RSloan, O::RSloanSpan, O::Dfs};
    Pdag p = Pdag::build(m, in, m.top_events(), opt);
    const auto& nodes = p.nodes();
    for (size_t mi = 0; mi < p.modules().size(); ++mi) {
      const auto& mod = p.modules()[mi];
      REQUIRE(mod.order_kinds.size() == 4);
      std::vector<uint32_t> rev = p.input_order(mi, 0);
      std::reverse(rev.begin(), rev.end());
      CHECK(p.input_order(mi, 1) == rev);
      // read-once AND/OR: only AND/OR gates, no node with two parent occurrences in the module
      bool ro = nodes[mod.node].kind != Pdag::Var;
      std::map<uint32_t, int> occ;
      for (uint32_t g : mod.gates) {
        if (nodes[g].kind != Pdag::And && nodes[g].kind != Pdag::Or) ro = false;
        for (Lit a : nodes[g].args)
          if (lit_node(a) != 0 && ++occ[lit_node(a)] > 1) ro = false;
      }
      if (ro) {
        ++read_once;
        CHECK(p.input_order(mi, 3) == mod.dfs_inputs);
      }
    }
  }
  CHECK(read_once > 0);
}

TEST_CASE("order race policies: same probability, deterministic") {
  for (const char* tree : {"isp9603", "das9201", "baobab1", "edf9201", "chinese"}) {
    Model m = load_aralia(tree);
    double p_ref = NAN;
    for (const char* pol : {"p0", "p1", "p2", "p3", "p4-1", "p4-2", "p4-3", "p4-1+topo16", "p2+s2", "pu", "pu+tc", "p0+w1",
                            "pf:rsloan-span,dfs,dfs-shared-first,force", "pf:rsloan,sloan+w8+sub"}) {
      AnalysisOptions opt;
      apply_race_policy(pol, opt.compile);
      Report rep = analyze(m, opt);
      Report rep2 = analyze(m, opt);
      REQUIRE(rep.tops.size() == 1);
      CHECK(rep.tops[0].P == rep2.tops[0].P);
      if (std::isnan(p_ref)) p_ref = rep.tops[0].P;
      CHECK(std::abs(rep.tops[0].P - p_ref) <= 1e-12 * p_ref);
    }
  }
  CompileOptions o;
  CHECK_THROWS(apply_race_policy("p9", o));
  CHECK_THROWS(apply_race_policy("p1+x", o));
  CHECK_THROWS(apply_race_policy("pu+e16x2+e4x3", o));
  CHECK_THROWS(apply_race_policy("pu+e0x2", o));
  apply_race_policy("pu+sub+e4x3+e16x2+fb", o);
  CHECK(o.race_sub);
  CHECK(o.race_fallback);
  REQUIRE(o.race_escalate.size() == 2);
  CHECK(o.race_escalate[0] == std::pair<size_t, size_t>{size_t(4) << 20, 3});
  CHECK(o.race_escalate[1] == std::pair<size_t, size_t>{size_t(16) << 20, 2});
}

TEST_CASE("order race escalation and fallback (Phase 2F) with small budgets: same probability, deterministic") {
  // race rounds at 256 and 1024 live nodes, escalation at 4096 (3 candidates) and 16384 (2), so that the
  // kept attempts are continued on small trees; with a small full budget the fallback is exercised
  int full_builds = 0;
  for (const char* tree : {"isp9603", "das9201", "baobab1", "edf9201", "chinese", "das9601"}) {
    Model m = load_aralia(tree);
    const double p_ref = analyze(m, AnalysisOptions{}).tops.at(0).P;
    for (const char* pol : {"p0", "pu+sub", "pu+sub+e4x3", "pu+sub+e4x3+e16x2+fb", "pu+sub+e4x2+fb+w1",
                            "pu+sub+e4x3+e16x2+fba", "pu+sub+e4x2+fba+w1"}) {
      for (size_t budget : {size_t(50'000'000), size_t(3000), size_t(6000), size_t(12000)}) {
        AnalysisOptions opt;
        apply_race_policy(pol, opt.compile);
        opt.compile.race_budgets[0] = 256;
        opt.compile.race_budgets[1] = 1024;
        for (auto& e : opt.compile.race_escalate) e.first >>= 10;  // 4M -> 4096, 16M -> 16384
        opt.compile.node_budget = budget;
        Report rep = analyze(m, opt);
        Report rep2 = analyze(m, opt);
        REQUIRE(rep.tops.size() == 1);
        REQUIRE(rep2.tops.size() == 1);
        CHECK(rep.tops[0].error == rep2.tops[0].error);
        if (!rep.tops[0].error.empty()) {  // budget exceeded by every order (small budget only)
          CHECK(budget < 50'000'000);
          continue;
        }
        CHECK(rep.tops[0].P == rep2.tops[0].P);
        CHECK(std::abs(rep.tops[0].P - p_ref) <= 1e-12 * p_ref);
        ++full_builds;
      }
    }
  }
  CHECK(full_builds >= 30);
}

TEST_CASE("race fallback over every raced order (Phase 2G, +fba)") {
  CompileOptions o;
  apply_race_policy("pf:rsloan-span,dfs,sloan,dfs-shared-first,force,force-span+w8+sub+e4x3+e16x2+fba", o);
  CHECK(o.race_fallback);
  CHECK(o.race_fallback_all);
  CHECK(o.race_work_factor == 8);
  apply_race_policy("pu+sub+e4x3+e16x2+fb", o);
  CHECK(o.race_fallback);
  CHECK_FALSE(o.race_fallback_all);
  apply_race_policy("p0", o);
  CHECK_FALSE(o.race_fallback);
  CHECK_FALSE(o.race_fallback_all);
  // jbd9601 with small race budgets (256 / 1024 live nodes, escalation at 4096 for 3 candidates and
  // 16384 for 2) and a 250,000-node full budget: the two candidates of the last escalation round
  // exceed the full budget (+fb fails, also without P9); an order dropped earlier in the race fits
  Model m = load_aralia("jbd9601");
  const double p_ref = analyze(m, AnalysisOptions{}).tops.at(0).P;
  const std::string pf = "pf:force,force-span,sloan,dfs,dfs-shared-first+w8+sub+e4x3+e16x2";
  auto run = [&](const std::string& pol) {
    AnalysisOptions opt;
    apply_race_policy(pol, opt.compile);
    opt.compile.race_budgets[0] = 256;
    opt.compile.race_budgets[1] = 1024;
    for (auto& e : opt.compile.race_escalate) e.first >>= 10;  // 4M -> 4096, 16M -> 16384
    opt.compile.node_budget = 250'000;
    return analyze(m, opt);
  };
  Report fb = run(pf + "+fb");
  REQUIRE(fb.tops.size() == 1);
  CHECK_FALSE(fb.tops[0].error.empty());
  Report fba = run(pf + "+fba"), fba2 = run(pf + "+fba");
  REQUIRE(fba.tops.size() == 1);
  REQUIRE(fba.tops[0].error.empty());
  CHECK(fba.stats.fallback_builds >= 2);  // more than the one other candidate of +fb
  CHECK(fba.stats.fallback_builds == fba2.stats.fallback_builds);
  CHECK(fba.tops[0].P == fba2.tops[0].P);
  CHECK(std::abs(fba.tops[0].P - p_ref) <= 1e-12 * p_ref);
  CHECK(analyze(m, AnalysisOptions{}).stats.fallback_builds == 0);  // default (p0): no fallback
}

TEST_CASE("race work cap on the full-budget builds (Phase 2H, +cap)") {
  CompileOptions o;
  apply_race_policy("pf:rsloan-span,dfs,sloan,dfs-shared-first,force,force-span+w8+sub+e4x3+e16x2+fba+cap2", o);
  CHECK(o.race_cap == 2);
  CHECK(o.race_fallback_all);
  CHECK_THROWS(apply_race_policy("pu+fba+cap0", o));
  CHECK_THROWS(apply_race_policy("pu+fba+capx", o));
  apply_race_policy("p0", o);
  CHECK(o.race_cap == 0);
  // Small race budgets (256 / 1024 live nodes, escalation at 4096 for 3 candidates and 16384 for 2) and small
  // full budgets: with +cap1 every full-budget build first runs with a work limit of 1 x the chosen order's
  // race lookups, and builds stopped by it are repeated without it. Wherever +fba builds a module, +fba+cap1
  // builds it too, with the same probability, deterministically; somewhere the cap stops a build (more full
  // builds).
  const std::string pf = "pf:force,force-span,sloan,dfs,dfs-shared-first+w8+sub+e4x3+e16x2+fba";
  int solved = 0, cap_acted = 0;
  for (const char* tree : {"jbd9601", "das9601", "edf9201", "chinese", "baobab1"}) {
    Model m = load_aralia(tree);
    const double p_ref = analyze(m, AnalysisOptions{}).tops.at(0).P;
    for (size_t budget : {size_t(250'000), size_t(50'000), size_t(12'000)}) {
      auto run = [&](const std::string& pol) {
        AnalysisOptions opt;
        apply_race_policy(pol, opt.compile);
        opt.compile.race_budgets[0] = 256;
        opt.compile.race_budgets[1] = 1024;
        for (auto& e : opt.compile.race_escalate) e.first >>= 10;  // 4M -> 4096, 16M -> 16384
        opt.compile.node_budget = budget;
        return analyze(m, opt);
      };
      Report fba = run(pf), cap = run(pf + "+cap1"), cap2 = run(pf + "+cap1");
      REQUIRE(cap.tops.size() == 1);
      REQUIRE(cap2.tops.size() == 1);
      CHECK(cap.tops[0].error == cap2.tops[0].error);
      CHECK(cap.stats.fallback_builds == cap2.stats.fallback_builds);
      if (!fba.tops.at(0).error.empty()) continue;
      REQUIRE(cap.tops[0].error.empty());
      CHECK(cap.tops[0].P == cap2.tops[0].P);
      CHECK(std::abs(cap.tops[0].P - p_ref) <= 1e-12 * p_ref);
      CHECK(cap.stats.fallback_builds >= fba.stats.fallback_builds);
      ++solved;
      if (cap.stats.fallback_builds > fba.stats.fallback_builds) ++cap_acted;
    }
  }
  CHECK(solved >= 5);
  CHECK(cap_acted >= 1);
}

