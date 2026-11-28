// VibeFTA — minimal interface to external BDD packages (BDD-library comparison, docs/ENGINES.md).
//
// The per-module BDD build of compile() (circuit.cpp, build_module) is written once against this
// interface. VibeFTA's own package (bdd.hpp) is used directly by default (no virtual calls, results
// bit-identical to the code before engines existed); --bdd-engine selects another implementation.
// Everything else (preprocessing, modules, variable orders, the order portfolio, the frozen circuit
// and every quantity computed from it) is identical for all engines.
//
// Contract:
//  - reset(n, budget): a fresh, history-independent manager with variables 0..n-1, variable i at
//    level i (static order, dynamic reordering off). Handles from before a reset are invalid.
//  - Every operation returns an OWNED handle (one reference); release() gives it back. Arguments
//    are borrowed. Handles are opaque 64-bit values; equal functions have equal handles.
//  - Live-node budget: an operation throws BudgetExceeded when the engine's live-node count exceeds
//    the budget (exactness depends on the library; see each adapter). After BudgetExceeded the
//    caller must reset() the engine.
//  - Traversal (for freezing into a circuit): terminal(), top_level() and cofactors() expose the
//    function graph. Cofactor handles are borrowed (valid while the argument is alive).
#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "vibefta/bdd.hpp"  // BudgetExceeded

namespace vibefta {

class BddEngine {
 public:
  using Ref = uint64_t;
  static constexpr uint32_t kTerminalLevel = 0xFFFFFFFFu;

  virtual ~BddEngine() = default;
  virtual std::string name() const = 0;
  virtual std::string version() const = 0;

  virtual void reset(uint32_t num_vars, size_t node_budget) = 0;
  virtual Ref var(uint32_t v) = 0;
  virtual Ref constant(bool value) = 0;
  virtual Ref copy(Ref f) = 0;  // a new reference to the same function
  virtual void release(Ref f) = 0;
  virtual Ref Not(Ref f) = 0;
  virtual Ref And(Ref f, Ref g) = 0;
  virtual Ref Or(Ref f, Ref g) = 0;
  virtual Ref Xor(Ref f, Ref g) = 0;
  virtual Ref Ite(Ref f, Ref g, Ref h) = 0;

  /// Level of the top variable of f (kTerminalLevel for constants).
  virtual uint32_t top_level(Ref f) = 0;
  /// -1 for an inner node, else the constant value (0 or 1).
  virtual int terminal(Ref f) = 0;
  /// Cofactors of f with respect to its top variable (borrowed handles).
  virtual void cofactors(Ref f, Ref* f0, Ref* f1) = 0;

  /// Live nodes now (as the library counts them) and the peak since the last reset.
  virtual size_t live_nodes() = 0;
  virtual size_t peak_nodes() = 0;

  /// Runs `work` in the context the library needs (e.g. inside a Lace worker for Sylvan).
  /// Exceptions thrown by `work` propagate to the caller.
  virtual void run(const std::function<void()>& work) { work(); }
};

struct BddEngineOptions {
  unsigned threads = 1;  // worker threads of the library (Sylvan, OxiDD); 1 = sequential
  size_t memory = 0;     // memory cap in bytes for libraries that need one (0 = default)
};

/// Engine names accepted by make_bdd_engine() in this build ("own" is always first; "own-iface" is
/// VibeFTA's own package behind this interface, used to test the generic code path).
std::vector<std::string> bdd_engine_names();
/// The engine `name`, or nullptr for "own" (the built-in direct path). Throws for unknown names
/// and for engines not compiled into this build.
std::unique_ptr<BddEngine> make_bdd_engine(const std::string& name, const BddEngineOptions& opt);

}  // namespace vibefta
