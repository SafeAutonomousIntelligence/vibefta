// fta — module-local static variable orders (internal to the core).
//
// The orders here are computed on one module at a time: the module's internal gates plus its
// inputs (variables and sub-module roots, each a single BDD variable of this module). All
// algorithms are structural (no probabilities), deterministic and iterative.
#pragma once

#include <cstdint>
#include <vector>

#include "vibefta/pdag.hpp"

namespace vibefta::order {

/// One module as a small rooted DAG with local ids: [0, n_inputs) are the inputs in the canonical
/// depth-first order of the module (the tie-break of every heuristic), then the gates, children
/// before parents. args[g] lists the children of gate n_inputs + g (with multiplicity).
struct ModuleGraph {
  uint32_t n_inputs = 0;
  std::vector<std::vector<uint32_t>> args;
  std::vector<uint32_t> outputs;  // local ids of the outputs, module root first
};

/// True for the orders computed here (per module); false for the global ones in pdag.cpp.
bool is_local(PdagOptions::Order o);

/// Returns a permutation of [0, n_inputs): the variable order, top variable first.
std::vector<uint32_t> compute(PdagOptions::Order o, const ModuleGraph& g);

/// Total cone span of an input order (permutation of [0, n_inputs), top first): the sum over the
/// gates of (last - first) position of the inputs below the gate (force-span's objective).
int64_t total_cone_span(const ModuleGraph& g, const std::vector<uint32_t>& order);

}  // namespace vibefta::order
