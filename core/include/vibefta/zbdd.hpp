// fta — zero-suppressed BDDs for families of cut sets (iterative operations).
#pragma once

#include <cstdint>
#include <vector>

#include "vibefta/bdd.hpp"

namespace vibefta {

class Zbdd {
 public:
  using Ref = uint32_t;
  static constexpr Ref EMPTY = 0;  // the empty family
  static constexpr Ref BASE = 1;   // the family {∅}
  static constexpr uint32_t kTerminal = 0xFFFFFFFFu;
  struct Node {
    uint32_t var, lo, hi;
  };

  explicit Zbdd(size_t node_budget = 50'000'000);

  /// Family lo ∪ {S ∪ {var} : S ∈ hi}; var must be smaller than every variable in lo and hi.
  Ref mk(uint32_t var, Ref lo, Ref hi);
  Ref Union(Ref a, Ref b);
  /// Sets of p that are not supersets of any set of q (Rauzy's "without").
  Ref Without(Ref p, Ref q);
  /// {x ∪ y : x ∈ a, y ∈ b}.
  Ref Product(Ref a, Ref b);

  const Node& node(Ref r) const { return nodes_[r]; }
  uint32_t var(Ref r) const { return nodes_[r].var; }
  size_t size() const { return nodes_.size(); }

 private:
  enum Op : uint32_t { OpUnion = 1, OpWithout = 2, OpProduct = 3 };
  Ref apply(Op op, Ref a, Ref b);
  void rehash();
  std::vector<Node> nodes_;
  std::vector<uint64_t> unique_;
  size_t unique_count_ = 0;
  size_t budget_;
  struct CacheEntry {
    uint32_t a, b, op, r;
  };
  std::vector<CacheEntry> cache_;
};

}  // namespace vibefta
