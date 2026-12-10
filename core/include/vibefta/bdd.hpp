// fta — reduced ordered BDD package with complement edges, tuned for fault trees.
//
// Edges are uint32: (node index << 1) | complement. Node 0 is the terminal ONE (ZERO = ¬ONE).
// Canonical form: the high edge is never complemented. Nodes are 16 bytes in a paged arena.
// All operations are iterative (explicit stacks). GC (mark & sweep) only between top-level ops.
//
// Computed caches (direct-mapped, lossy, cleared by GC). As in CUDD, AND skips the cache for a pair
// of operands that are each referenced at most once (its result could only be needed again through
// a cached ancestor). The reference counts for that rule (Node::aux) are the parent edges plus the
// roots of the last collection; they never influence a result, only what is cached.
//
// Variables and levels. var(v) creates variable v; Node::level is the variable's current position
// in the order (level 0 = top). Without reordering, level == variable. Dynamic reordering (Rudell's
// sifting, sift()) permutes levels by adjacent swaps that rewrite nodes in place, so every edge held
// by the caller keeps its function. The unique table is keyed by (variable, lo, hi): nodes that only
// change level during a swap keep their hash slot.
#pragma once

#include <algorithm>
#include <cstdint>
#include <memory>
#include <stdexcept>
#include <vector>

namespace vibefta {

struct BudgetExceeded : std::runtime_error {
  using std::runtime_error::runtime_error;
};

class Bdd {
 public:
  using Edge = uint32_t;
  static constexpr Edge ONE = 0, ZERO = 1;
  static constexpr uint32_t kTerminalLevel = 0xFFFFFFFFu;

  struct Node {
    uint32_t level, lo, hi, aux;  // aux: references (see above; exact while reordering); free-list link
  };

  explicit Bdd(size_t node_budget = 50'000'000);

  /// Projection function of variable v (new variables are appended at the bottom of the order).
  Edge var(uint32_t v) {
    ensure_vars(v + 1);
    return mk(var2level_[v], ZERO, ONE);
  }
  Edge And(Edge f, Edge g);
  Edge Or(Edge f, Edge g) { return And(f ^ 1u, g ^ 1u) ^ 1u; }
  Edge Ite(Edge f, Edge g, Edge h);
  Edge Xor(Edge f, Edge g) { return Ite(f, g ^ 1u, g); }
  /// At least k of the arguments (multiset), O(k·(n-k+1)) ITE operations.
  Edge AtLeast(uint32_t k, std::vector<Edge> args);

  uint32_t level(Edge e) const { return node(e >> 1).level; }
  const Node& node(uint32_t i) const { return pages_[i >> kPageBits][i & kPageMask]; }

  /// Garbage collection: keeps everything reachable from roots (node indices are stable).
  void gc(const std::vector<Edge>& roots);
  size_t live_nodes() const { return allocated_ - free_count_; }
  size_t peak_nodes() const { return peak_; }
  /// Deterministic work counters (cumulative over the manager's life, not cleared by reset()):
  /// nodes created, AND and ITE computed-cache lookups.
  struct Counters {
    uint64_t created = 0, and_lookups = 0, ite_lookups = 0;
  };
  const Counters& counters() const { return counters_; }
  /// Work limit (research switch of the order race, Phase 2E): BudgetExceeded once the AND + ITE
  /// cache lookups of counters() exceed `total` (absolute; UINT64_MAX = none; reset() clears it).
  /// Deterministic. Thrown between node creations, so the arena stays consistent as with the node
  /// budget.
  void set_work_limit(uint64_t total) { work_limit_ = total; }
  /// Call between top-level operations; collects garbage when the arena grew enough.
  void maybe_gc(const std::vector<Edge>& roots);
  /// True when maybe_gc() would collect now (lets callers build the root list only when needed).
  bool gc_due() const { return live_nodes() >= gc_threshold_; }
  /// Forgets all nodes and variables (keeps allocated pages): a clean, history-independent state,
  /// so that a module compiles identically whichever thread or previous work used this manager.
  void reset();
  /// Computed-cache sizes relative to the unique table (AND cache = slots / and_div, ITE cache =
  /// slots / ite_div; defaults 2 and 8; powers of two). Tuning knob of the BDD-library replay
  /// benchmark (docs/BDD_TRACES.md); takes effect at the next table growth.
  void set_cache_divisors(uint32_t and_div, uint32_t ite_div) {
    and_div_ = and_div;
    ite_div_ = ite_div;
  }
  /// Test hook: keeps the computed caches in the dense form from now on (lookups, counters and
  /// results are the same in both forms, see Cache).
  void dense_caches() {
    and_cache_.make_dense();
    ite_cache_.make_dense();
  }
  /// Bytes held by the node arena, the unique table and the computed caches.
  size_t memory_bytes() const {
    return pages_.size() * (sizeof(Node) << kPageBits) + unique_.size() * sizeof(uint64_t) + and_cache_.bytes() +
           ite_cache_.bytes();
  }
  void set_budget(size_t b) {
    budget_ = b;
    gc_threshold_ = std::max<size_t>(std::min<size_t>(b / 2, 1u << 20), 1024);
  }

  // ---- dynamic variable reordering (Rudell's sifting) ----
  // Deterministic: variables are sifted in order of decreasing level size (ties: lower variable
  // first); every limit is a node or step count, never time.
  struct SiftOptions {
    bool converge = false;    // repeat passes while the size decreases
    double max_growth = 1.2;  // stop moving a variable once size > max_growth * best size
    size_t max_work = 0;      // node visits over all swaps (0 = unlimited); the variable being moved
                              // is still returned to its best position when the budget runs out
    size_t max_vars = 0;      // variables sifted per pass (0 = all)
    size_t max_passes = 8;    // with converge
  };
  struct SiftStats {
    size_t before = 0, after = 0, swaps = 0, work = 0, passes = 0;
  };
  /// Reorders to reduce the number of nodes reachable from `roots`, which must contain every edge
  /// the caller still needs (all other nodes are garbage collected first). Edges in `roots` stay
  /// valid and keep their functions. Never throws BudgetExceeded (the size may briefly exceed the
  /// budget, by at most the max_growth factor plus one level).
  SiftStats sift(const std::vector<Edge>& roots, const SiftOptions& opt);
  /// Moves to the given order (level_vars[l] = variable at level l, a permutation of all variables)
  /// by adjacent swaps; same guarantees as sift(). Returns the number of swaps.
  size_t reorder_to(const std::vector<Edge>& roots, const std::vector<uint32_t>& level_vars);
  /// Swaps the variables at levels `level` and `level + 1` (test hook; same guarantees as sift()).
  void swap_adjacent(const std::vector<Edge>& roots, uint32_t level);
  uint32_t num_vars() const { return (uint32_t)var2level_.size(); }
  uint32_t var_at_level(uint32_t l) const { return level2var_[l]; }
  uint32_t level_of_var(uint32_t v) const { return var2level_[v]; }

 private:
  static constexpr int kPageBits = 20;
  static constexpr uint32_t kPageMask = (1u << kPageBits) - 1;

  Node& node_mut(uint32_t i) { return pages_[i >> kPageBits][i & kPageMask]; }
  Edge mk(uint32_t level, Edge lo, Edge hi);
  // And / Ite for computed caches that are dense (kDense) or possibly sparse at the call
  template <bool kDense>
  Edge and_impl(Edge f, Edge g);
  template <bool kDense>
  Edge ite_impl(Edge f, Edge g, Edge h);
  uint32_t alloc();
  void ensure_vars(uint32_t n);
  static uint64_t hash3(uint32_t a, uint32_t b, uint32_t c);
  /// Unique-table hash of a node: by variable, so that it is invariant under level swaps.
  uint64_t key_hash(uint32_t level, Edge lo, Edge hi) const { return hash3(level2var_[level], lo, hi); }
  void unique_insert(uint32_t idx, uint64_t h);
  void unique_remove(uint32_t idx, uint64_t h);
  void unique_make_room(size_t extra);
  void unique_rehash(size_t new_size);
  [[noreturn]] void throw_work_limit();
  void cofactors(Edge e, uint32_t lvl, Edge* e0, Edge* e1) const {
    const Node& n = node(e >> 1);
    if (n.level != lvl) {
      *e0 = *e1 = e;
    } else {
      uint32_t c = e & 1u;
      *e0 = n.lo ^ c;
      *e1 = n.hi ^ c;
    }
  }

  // reordering internals
  void reorder_begin(const std::vector<Edge>& roots);
  void reorder_end();
  size_t swap_levels(uint32_t i);
  void ref_inc(Edge e) {
    if (e >> 1) ++node_mut(e >> 1).aux;
  }
  void ref_dec(Edge e, uint32_t ylevel);
  void free_node(uint32_t i);
  void sift_var(uint32_t v, const SiftOptions& opt, SiftStats& st, size_t work_limit);

  std::vector<std::unique_ptr<Node[]>> pages_;
  uint32_t allocated_ = 0;   // high-water index
  uint32_t free_head_ = 0;   // 0 = empty (node 0 is never free)
  size_t free_count_ = 0;
  size_t peak_ = 0;
  Counters counters_;
  uint64_t work_limit_ = UINT64_MAX;
  size_t budget_;
  size_t gc_threshold_ = 1u << 20;

  std::vector<uint64_t> unique_;  // slot: (fingerprint << 32) | index; 0 = empty; kTomb = deleted
  size_t unique_count_ = 0;
  size_t unique_tomb_ = 0;
  static constexpr uint64_t kTomb = uint64_t(1) << 32;  // index 0: the terminal is never stored

  std::vector<uint32_t> level2var_, var2level_;

  struct AndEntry {
    uint32_t f, g, r, epoch;
  };
  struct IteEntry {
    uint32_t f, g, h, r, epoch, pad;
  };
  /// A direct-mapped computed cache of size() slots (an entry is valid only with the current epoch).
  /// Stored sparsely while few slots are in use (an open-addressing table slot -> entry), densely
  /// (size() entries) once more than size() / 16 slots are: a manager that only builds small
  /// modules never allocates and zeroes the full tables (about 1.4 MB, most of the fixed cost per
  /// tree). Both forms hold exactly the same entries, so every lookup, and with it every work
  /// counter, is the same as with a dense table.
  template <class E>
  class Cache {
   public:
    Cache() = default;
    Cache(const Cache&) = delete;
    Cache& operator=(const Cache&) = delete;
    Cache(Cache&& o) noexcept { *this = std::move(o); }
    Cache& operator=(Cache&& o) noexcept {  // (race attempts swap whole managers, circuit.cpp)
      n_ = o.n_;
      dense_ = std::move(o.dense_);
      keys_ = std::move(o.keys_);
      vals_ = std::move(o.vals_);
      count_ = o.count_;
      d_ = dense_.empty() ? nullptr : dense_.data();
      o.dense_.clear();
      o.keys_.clear();
      o.vals_.clear();
      o.count_ = 0;
      o.d_ = nullptr;
      return *this;
    }
    size_t size() const { return n_; }
    size_t bytes() const { return dense_.size() * sizeof(E) + keys_.size() * (sizeof(uint32_t) + sizeof(E)); }
    /// size() = n, every slot empty (std::vector::assign).
    void assign(size_t n) {
      n_ = n;
      if (dense_.empty()) clear();
      else dense_.assign(n, E{});
      d_ = dense_.empty() ? nullptr : dense_.data();
    }
    /// size() = n <= size(); the entries need not survive (the caller starts a new epoch): a dense
    /// table keeps its memory and writes nothing.
    void shrink(size_t n) {
      n_ = n;
      if (dense_.empty()) clear();
      else dense_.resize(n);
      d_ = dense_.empty() ? nullptr : dense_.data();
    }
    /// Empties every slot (epoch wrap-around).
    void wipe() {
      if (dense_.empty()) clear();
      else std::fill(dense_.begin(), dense_.end(), E{});
    }
    void make_dense() {
      if (dense_.empty()) to_dense();
    }
    /// A new epoch began: entries of older epochs never match again (sparse: dropped).
    void new_epoch() {
      if (dense_.empty()) clear();
    }
    bool dense() const { return d_ != nullptr; }
    // dense form only (And/Ite are instantiated for each form, so the dense loop has no extra test)
    const E& dense_get(uint32_t s) const { return d_[s]; }
    void dense_put(uint32_t s, const E& e) { d_[s] = e; }
    // either form (the sparse one may turn dense on a put)
    const E& get(uint32_t s) const {
      if (d_) [[likely]]
        return d_[s];
      return sparse_get(s);
    }
    void put(uint32_t s, const E& e) {
      if (d_) [[likely]]
        d_[s] = e;
      else
        sparse_put(s, e);
    }

   private:
    static constexpr uint32_t kNone = 0xFFFFFFFFu;  // never a slot (size() <= 2^31)
    [[gnu::noinline]] const E& sparse_get(uint32_t s) const {
      if (count_ == 0) return empty_;
      const size_t mask = keys_.size() - 1;
      for (size_t i = s & mask;; i = (i + 1) & mask) {
        if (keys_[i] == s) return vals_[i];
        if (keys_[i] == kNone) return empty_;
      }
    }
    [[gnu::noinline]] void sparse_put(uint32_t s, const E& e) {
      if ((count_ + 1) * 2 > keys_.size()) {
        if (count_ + 1 > std::max<size_t>(n_ / 16, 64)) {
          to_dense();
          d_[s] = e;
          return;
        }
        rehash(std::max<size_t>(256, keys_.size() * 2));
      }
      const size_t mask = keys_.size() - 1;
      size_t i = s & mask;
      while (keys_[i] != kNone && keys_[i] != s) i = (i + 1) & mask;
      if (keys_[i] == kNone) {
        keys_[i] = s;
        ++count_;
      }
      vals_[i] = e;
    }
    void clear() {
      if (count_) std::fill(keys_.begin(), keys_.end(), kNone);
      count_ = 0;
    }
    void rehash(size_t cap) {
      std::vector<uint32_t> keys(cap, kNone);
      std::vector<E> vals(cap);
      const size_t mask = cap - 1;
      for (size_t j = 0; j < keys_.size(); ++j) {
        if (keys_[j] == kNone) continue;
        size_t i = keys_[j] & mask;
        while (keys[i] != kNone) i = (i + 1) & mask;
        keys[i] = keys_[j];
        vals[i] = vals_[j];
      }
      keys_.swap(keys);
      vals_.swap(vals);
    }
    void to_dense() {
      dense_.assign(n_, E{});
      d_ = dense_.data();
      for (size_t j = 0; j < keys_.size(); ++j)
        if (keys_[j] != kNone) dense_[keys_[j]] = vals_[j];
      std::vector<uint32_t>().swap(keys_);
      std::vector<E>().swap(vals_);
      count_ = 0;
    }
    size_t n_ = 0;
    std::vector<E> dense_;        // dense form (non-empty) ...
    E* d_ = nullptr;              // dense_.data() in the dense form, else null
    std::vector<uint32_t> keys_;  // ... or sparse form: slot per position (kNone = free), power of two
    std::vector<E> vals_;
    size_t count_ = 0;            // sparse: slots in use
    E empty_{};                   // epoch 0: never valid
  };
  Cache<AndEntry> and_cache_;
  Cache<IteEntry> ite_cache_;
  uint32_t epoch_ = 1;  // computed-cache entries are valid only with the current epoch
  void next_epoch();
  // initial table sizes (reset() restores them): unique table slots, AND and ITE cache entries
  static constexpr size_t kInitUnique = size_t(1) << 12, kInitAndCache = size_t(1) << 16,
                          kInitIteCache = size_t(1) << 14;
  uint32_t and_div_ = 2, ite_div_ = 8;

  static constexpr uint32_t kNoSlot = 0xFFFFFFFFu;
  struct Frame {  // pending AND step: operands, second cofactor pair, first result, cache slot
    Edge f, g, f1, g1, r0;
    uint32_t lvl, slot, stage;
  };
  struct IteFrame {  // pending ITE step (normalised operands; the result is complemented if neg)
    Edge f, g, h, f1, g1, h1, r0;
    uint32_t lvl, stage, neg;
  };
  std::vector<Frame> stack_;
  std::vector<IteFrame> ite_stack_;

  // reordering state (valid only while reordering_)
  bool reordering_ = false;
  std::vector<std::vector<uint32_t>> level_nodes_;  // live nodes per level
  struct Dep {  // node at the upper level that depends on the lower variable
    uint32_t f;
    Edge f0, f1, f00, f01, f10, f11;
  };
  std::vector<Dep> dep_;
  std::vector<uint32_t> next_upper_, next_lower_;
};

}  // namespace vibefta
