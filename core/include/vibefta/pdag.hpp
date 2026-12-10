// fta — propositional DAG (Boolean graph) and preprocessing.
//
// Nodes: constant TRUE (node 0), variables (atoms), gates AND / OR / ATLEAST(k) / XOR(2).
// Negation is an edge attribute: a literal is (node << 1) | negated. Gates are hash-consed and
// simplified on construction. All algorithms are iterative (no recursion on model depth).
#pragma once

#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

#include "vibefta/instance.hpp"
#include "vibefta/model.hpp"

namespace vibefta {

using Lit = uint32_t;
inline Lit mk_lit(uint32_t node, bool neg = false) { return (node << 1) | (neg ? 1u : 0u); }
inline uint32_t lit_node(Lit l) { return l >> 1; }
inline bool lit_neg(Lit l) { return l & 1u; }
constexpr Lit kTrue = 0, kFalse = 1;
constexpr Lit kNoLit = 0xFFFFFFFFu;

struct PdagOptions {
  bool coalesce = true;          // P4
  bool new_modules = true;       // P6: group the independent arguments of AND/OR gates into new modules
  bool optimize = true;          // P9: Boolean optimization of shared variables
  // From SCRAM's preprocessor (Phase 2D, measured: bench/results/p2-scram-passes):
  bool merge_common = true;      // P7: merge common arguments of AND/OR gates into shared gates
  bool distributivity = true;    // P8: AND(OR(a,b), OR(a,c)) -> OR(a, AND(b,c)) (and the dual), absorption
  bool modules = true;           // P5: compile independent modules separately
  uint32_t module_min_vars = 4;  // smaller modules are inlined into their parent
  // Static variable orders (structural only, deterministic). Dfs, DfsSharedFirst, Force and Topo are
  // global (one order of the whole PDAG, restricted to each module); the others are computed per
  // module (core/src/pdag_order.cpp, sources cited there).
  enum class Order : uint8_t {
    Dfs,             // depth-first, canonical argument order
    DfsSharedFirst,  // depth-first, arguments with more parents first
    Force,           // FORCE on the gate/argument graph, 20 iterations from Dfs
    DfsHeavy,        // depth-first, heaviest argument (most leaves) first
    DfsLight,        // depth-first, lightest argument first
    Dwa,             // Minato's dynamic weight assignment
    ForceSpan,       // hypergraph FORCE, multi-start, best total cone span
    Sloan,           // Sloan wavefront reduction on the gate/argument graph
    Level,           // deepest variable (longest path from the root) first
    Topo,            // SCRAM's topological order: gate arguments first, more parents first
    MinSpan,         // of the ten orders above, the one with the smallest total cone span (no BDD built)
    RSloan,          // Sloan reversed: the first-numbered input at the bottom (Track B, rule D1)
    RSloanSpan,      // reversed Sloan from 6 bottom candidates, smallest total cone span (Track B, rule D4)
  };
  Order order = Order::RSloanSpan;  // the order used alone, and the first one raced by the portfolio
  bool auto_order = true;           // deterministic portfolio: `order`, then the rest of `portfolio` (compile())
  // The default race "u" (CompileOptions); the earlier default "p0" raced dfs, dfs-shared-first, force
  // (apply_race_policy)
  std::vector<Order> portfolio{Order::RSloanSpan, Order::Dfs,   Order::Sloan,
                               Order::DfsSharedFirst, Order::Force, Order::ForceSpan};
  static const char* order_name(Order o);
  static bool parse_order(const std::string& name, Order& o);  // false if unknown
  static std::vector<Order> all_orders();
  std::vector<std::string> observable;  // gates whose values are wanted (never coalesced away)
};

class Pdag {
 public:
  enum Kind : uint8_t { Const, Var, And, Or, AtLeast, Xor };
  struct Node {
    Kind kind;
    uint32_t k = 0;     // AtLeast
    uint32_t atom = 0;  // Var
    std::vector<Lit> args;
  };
  struct Module {
    uint32_t node;                     // root node of the module (a gate, or a var for trivial roots)
    std::vector<uint32_t> inputs;      // var nodes or sub-module root nodes, in variable order
    // Portfolio of variable orders: kind of entry k, and the order itself ([0] == inputs). Entries of
    // module-local kinds are computed on first use (Pdag::input_order); read them through it.
    std::vector<PdagOptions::Order> order_kinds;
    mutable std::vector<std::vector<uint32_t>> input_orders;
    std::vector<uint32_t> dfs_inputs;  // inputs in depth-first order from the root (canonical)
    std::vector<uint32_t> gates;       // internal gate nodes, children before parents
    std::vector<uint32_t> submodules;  // module indices (children)
    std::vector<uint32_t> outputs;     // nodes whose function is needed: node + observable gates inside
    // The global orders (dfs, dfs-shared-first, force, topo) restricted to the module: candidates of
    // MinSpan (filled only when MinSpan is in the portfolio).
    std::vector<std::vector<uint32_t>> global_orders;
    // Research hook FTA_DUMP_STUDY (core/src/circuit.cpp): the ten static orders of all_orders()
    // without MinSpan, in that order; empty unless the variable is set. Never used for compiling.
    std::vector<std::vector<uint32_t>> study_orders;
  };
  struct Stats {
    size_t gates_input = 0, gates = 0, vars = 0, modules = 0, max_module_inputs = 0;
    size_t p9_rewrites = 0, p9_work = 0, p9_size = 0;  // p9_size: nodes + edges when P9 starts
    size_t p7_merges = 0, p8_rewrites = 0;  // new gates of P7, rewritten gates of P8
    double order_ms = 0;  // global static orders computed in build_modules (diagnostics only)
  };

  /// Builds the DAG for the given root events (gate or basic/house event ids).
  static Pdag build(const Model& m, const Instance& in, const std::vector<std::string>& roots, const PdagOptions& opt);

  const std::vector<Node>& nodes() const { return nodes_; }
  const std::vector<Lit>& roots() const { return roots_; }
  /// Literal of each model gate after preprocessing (kNoLit if not reachable from the roots).
  Lit gate_lit(uint32_t gate_index) const { return gate_lit_[gate_index]; }
  const std::vector<Module>& modules() const { return modules_; }  // children before parents
  /// Variable order k (portfolio entry k) of module mi, computed on first use. Concurrent calls
  /// are safe for different modules (each module is compiled by one thread).
  const std::vector<uint32_t>& input_order(size_t mi, size_t k) const;
  int module_of(uint32_t node) const {
    auto it = module_index_.find(node);
    return it == module_index_.end() ? -1 : (int)it->second;
  }
  bool coherent() const { return coherent_; }
  Stats stats;

 private:
  Lit make_gate(Kind kind, std::vector<Lit> args, uint32_t k = 0);
  Lit var_lit(uint32_t atom);
  /// Renumbers reachable nodes in post-order; remaps roots and gate literals.
  /// new_id (optional) receives the new node index of every old node (UINT32_MAX if dropped).
  void compact(std::vector<uint32_t>* new_id = nullptr);
  void coalesce_pass(const std::vector<uint8_t>& keep);
  bool boolean_optimization_pass();
  bool merge_common_args_pass(Kind op);  // P7
  bool distributivity_pass();            // P8
  /// Visit ranges of the module detection: a node's subgraph is visited only within [lo, hi]; a
  /// gate's own DFS window is (enter, exit).
  struct Visits {
    std::vector<uint32_t> enter, exit, lo, hi;
  };
  void detect_modules(std::vector<uint8_t>& is_module, Visits* visits = nullptr) const;
  bool create_modules(uint32_t min_vars);
  static std::vector<PdagOptions::Order> wanted_orders(const PdagOptions& opt);
  /// Positions of every node in the global orders (slots 0 dfs, 1 dfs-shared-first, 2 force, 3 topo;
  /// empty if not wanted); all_end: end of each gate's DFS window (slots 0, 1, 3).
  void global_positions(const std::vector<PdagOptions::Order>& wanted, std::vector<std::vector<uint32_t>>& all_pos,
                        std::vector<std::vector<uint32_t>>& all_end);
  void build_modules(const PdagOptions& opt, const std::vector<uint8_t>& observable_node);
  std::vector<uint32_t> local_order(const Module& m, PdagOptions::Order o) const;
  Lit remap(Lit l, const std::vector<Lit>& memo) const {
    if (l == kNoLit) return kNoLit;
    uint32_t n = lit_node(l);
    return n == 0 ? l : (memo[n] ^ (l & 1u));
  }

  std::vector<Node> nodes_;
  std::unordered_multimap<uint64_t, uint32_t> hashcons_;  // structural hash -> node (verified on lookup)
  int64_t find_gate(uint64_t key, Kind kind, uint32_t k, const std::vector<Lit>& sorted) const;
  std::vector<int64_t> atom_var_;
  std::vector<Lit> roots_;
  std::vector<Lit> gate_lit_;
  std::vector<Module> modules_;
  std::vector<std::vector<uint32_t>> atom_rank_;  // global order positions per atom before P6 (if it changed the graph)
  std::unordered_map<uint32_t, uint32_t> module_index_;
  bool coherent_ = true;
};

}  // namespace vibefta
