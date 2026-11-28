// BDD engines (docs/ENGINES.md): every engine of this build compiles the same circuits as the own
// package for a fixed variable order, and the generic path ("own-iface") is exact.
#include <cmath>
#include <string>

#include "doctest.h"
#include "vibefta/analysis.hpp"
#include "vibefta/bdd_engine.hpp"
#include "vibefta/io.hpp"

using namespace vibefta;

namespace {
Model load_aralia(const char* name) {
  auto r = io::load_file(std::string(FTA_SOURCE_DIR) + "/tests/models/aralia/" + name + ".xml");
  REQUIRE(r.ok());
  return r.model;
}
}  // namespace

TEST_CASE("bdd engines: names and factory") {
  auto names = bdd_engine_names();
  REQUIRE(names.size() >= 2);
  CHECK(names[0] == "own");
  CHECK(make_bdd_engine("own", {}) == nullptr);
  CHECK_THROWS(make_bdd_engine("no-such-engine", {}));
}

TEST_CASE("bdd engines: same circuit and probability as the own package") {
  for (const char* tree : {"baobab1", "das9201", "edf9206", "isp9605", "chinese"}) {
    Model m = load_aralia(tree);
    for (bool fixed_order : {true, false}) {
      AnalysisOptions base;
      base.compile.pdag.auto_order = !fixed_order;
      base.importance = true;
      Report ref = analyze(m, base);
      REQUIRE(ref.tops.size() == 1);
      REQUIRE(!std::isnan(ref.tops[0].P));
      for (const auto& name : bdd_engine_names()) {
        if (name == "own") continue;
        CAPTURE(tree);
        CAPTURE(name);
        AnalysisOptions opt = base;
        opt.compile.bdd_engine = name;
        Report rep = analyze(m, opt);
        REQUIRE(rep.tops.size() == 1);
        CHECK(rep.stats.engine == name);
        if (fixed_order) {
          // one static order: the same canonical BDD, frozen into the same node set
          CHECK(rep.stats.circuit_nodes == ref.stats.circuit_nodes);
          CHECK(rep.tops[0].P == ref.tops[0].P);
          CHECK(rep.tops[0].Q == ref.tops[0].Q);
        } else {
          // the order race runs on each engine's own node counts and may choose another order
          CHECK(std::abs(rep.tops[0].P - ref.tops[0].P) <= 1e-12 * ref.tops[0].P);
        }
      }
    }
  }
}

TEST_CASE("bdd engines: budget exceeded is reported, the engine stays usable") {
  Model m = load_aralia("das9601");
  for (const auto& name : bdd_engine_names()) {
    if (name == "own") continue;
    CAPTURE(name);
    AnalysisOptions opt;
    opt.compile.bdd_engine = name;
    opt.compile.node_budget = 2000;
    Report rep = analyze(m, opt);
    REQUIRE(rep.tops.size() == 1);
    CHECK(std::isnan(rep.tops[0].P));
    opt.compile.node_budget = 50'000'000;
    Report ok = analyze(m, opt);
    CHECK(!std::isnan(ok.tops[0].P));
  }
}
