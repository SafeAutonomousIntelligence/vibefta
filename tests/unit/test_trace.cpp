// BDD operation traces (docs/BDD_TRACES.md): recording does not change results, and replaying a
// recorded trace on the own package reproduces the reference node counts and probability.
#include <cmath>
#include <cstdio>
#include <filesystem>
#include <string>

#include "../../bench/bddreplay/own_replay.hpp"
#include "doctest.h"
#include "vibefta/analysis.hpp"
#include "vibefta/io.hpp"

using namespace vibefta;

TEST_CASE("bdd trace: record and replay on the own package") {
  const std::string path = (std::filesystem::temp_directory_path() / "vibefta_test_trace.txt").string();
  for (const char* tree : {"das9201", "edf9206", "baobab1", "isp9605", "chinese"}) {
    auto r = io::load_file(std::string(FTA_SOURCE_DIR) + "/tests/models/aralia/" + tree + ".xml");
    REQUIRE(r.ok());
    for (bool fixed_order : {false, true}) {
      AnalysisOptions opt;
      opt.compile.pdag.auto_order = !fixed_order;
      Report plain = analyze(r.model, opt);
      opt.compile.record_trace = path;
      Report rec = analyze(r.model, opt);
      REQUIRE(plain.tops.size() == 1);
      // recording changes nothing
      CHECK(rec.tops[0].P == plain.tops[0].P);
      CHECK(rec.stats.circuit_nodes == plain.stats.circuit_nodes);
      CHECK(rec.stats.module_order == plain.stats.module_order);

      const replay::Trace t = replay::load(path);
      CHECK(t.modules.size() == plain.stats.modules);
      REQUIRE(t.expect.size() == 1);
      CHECK(t.expect[0].first == plain.tops[0].P);
      replay::Result res = replay::replay_own(t, {});
      CHECK(res.error.empty());
      CHECK(res.count_mismatch == 0);
      CHECK(res.max_rel_err == 0.0);  // same arithmetic as evaluate(): bit-identical
      CHECK(res.ok);
      // a different cache configuration builds the same BDDs
      replay::Result res2 = replay::replay_own(t, {1, 16, 0});
      CHECK(res2.ok);
    }
  }
  std::remove(path.c_str());
}
