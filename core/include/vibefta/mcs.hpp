// fta — minimal cut sets from the compiled BDDs (Rauzy's minsol into a ZBDD).
//
// Semantics: minimal sets of atoms which, set to failed with all other atoms working, make the
// root true. For non-coherent trees this is the "monotone hull" (negations ignored; the usual PSA
// convention). Modules are substituted with the rule verified in design review R2:
// m(all-false) = 0 -> (Z_m x K1) u K0;  m(all-false) = 1 -> use minsol(not m) with roles swapped.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "vibefta/circuit.hpp"
#include "vibefta/zbdd.hpp"

namespace vibefta {

struct CutSets {
  unsigned __int128 count = 0;               // exact number of minimal cut sets
  std::vector<double> by_order;              // count per order (double; index = order)
  double rare_event = 0;                     // sum of cut set probabilities
  struct Set {
    std::vector<uint32_t> atoms;
    double p;
  };
  std::vector<Set> top;                      // most probable sets (>= cutoff), descending
  size_t zbdd_nodes = 0;
};

struct McsOptions {
  size_t top_k = 100;     // number of most probable cut sets to list
  double cutoff = 0;      // only list sets with probability >= cutoff
  size_t node_budget = 50'000'000;
};

/// Minimal cut sets of root `root`. p: atom probabilities (one lane). Throws BudgetExceeded.
CutSets minimal_cut_sets(const Compiled& c, size_t root, const std::vector<double>& p, const McsOptions& opt);

std::string to_decimal(unsigned __int128 v);

}  // namespace vibefta
