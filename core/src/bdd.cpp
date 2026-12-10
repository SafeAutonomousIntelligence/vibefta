#include "vibefta/bdd.hpp"

#include <algorithm>
#include <string>

namespace vibefta {

namespace {
inline uint64_t mix64(uint64_t x) {
  x ^= x >> 33;
  x *= 0xff51afd7ed558ccdULL;
  x ^= x >> 33;
  x *= 0xc4ceb9fe1a85ec53ULL;
  x ^= x >> 33;
  return x;
}
}  // namespace

uint64_t Bdd::hash3(uint32_t a, uint32_t b, uint32_t c) {
  return mix64(((uint64_t)a << 32 | b) ^ ((uint64_t)c * 0x9E3779B97F4A7C15ULL));
}

Bdd::Bdd(size_t node_budget) : budget_(node_budget) {
  gc_threshold_ = std::min<size_t>(gc_threshold_, std::max<size_t>(node_budget / 2, 1024));
  pages_.emplace_back(new Node[1u << kPageBits]);
  node_mut(0) = {kTerminalLevel, 0, 0, 0};
  allocated_ = 1;
  unique_.assign(kInitUnique, 0);
  and_cache_.assign(kInitAndCache);
  ite_cache_.assign(kInitIteCache);
}

void Bdd::next_epoch() {
  if (++epoch_ == 0) {  // wrapped (after 2^32 collections or resets): clear the caches once
    and_cache_.wipe();
    ite_cache_.wipe();
    epoch_ = 1;
  }
  and_cache_.new_epoch();
  ite_cache_.new_epoch();
}

uint32_t Bdd::alloc() {
  // the budget is checked before a slot is taken, so that a BudgetExceeded leaves the arena
  // consistent (a suspended race attempt can be resumed, circuit.cpp)
  const size_t live = live_nodes() + 1;
  if (live > peak_) peak_ = live;
  if (live > budget_ && !reordering_)
    throw BudgetExceeded("BDD node budget of " + std::to_string(budget_) + " nodes exceeded");
  ++counters_.created;
  uint32_t i;
  if (free_head_) {
    i = free_head_;
    free_head_ = node(i).aux;
    --free_count_;
  } else {
    i = allocated_++;
    if ((i >> kPageBits) >= pages_.size()) pages_.emplace_back(new Node[1u << kPageBits]);
  }
  return i;
}

void Bdd::ensure_vars(uint32_t n) {
  // new variables go to the bottom of the order (identity while nothing was reordered)
  while (var2level_.size() < n) {
    var2level_.push_back((uint32_t)level2var_.size());
    level2var_.push_back((uint32_t)var2level_.size() - 1);
  }
}

void Bdd::unique_insert(uint32_t idx, uint64_t h) {
  size_t mask = unique_.size() - 1;
  size_t s = h & mask;
  while (unique_[s]) s = (s + 1) & mask;  // tombstones are not reused (lookups stop at empty slots)
  unique_[s] = ((h >> 32) << 32) | idx;
  ++unique_count_;
}

void Bdd::unique_remove(uint32_t idx, uint64_t h) {
  size_t mask = unique_.size() - 1;
  for (size_t s = h & mask;; s = (s + 1) & mask) {
    uint64_t slot = unique_[s];
    if (!slot) throw std::logic_error("BDD unique table: node not found");
    if ((uint32_t)slot == idx) {
      unique_[s] = kTomb;
      --unique_count_;
      ++unique_tomb_;
      return;
    }
  }
}

void Bdd::unique_make_room(size_t extra) {
  if ((unique_count_ + unique_tomb_ + extra) * 10 <= unique_.size() * 7) return;
  size_t s = unique_.size();
  if (unique_tomb_ == 0) {
    s *= 2;  // the classic growth step (no tombstones outside reordering)
  } else {
    while ((unique_count_ + extra) * 3 > s) s *= 2;  // purge tombstones; then at most 1/3 full
  }
  while ((unique_count_ + extra) * 10 > s * 7) s *= 2;
  unique_rehash(s);
}

void Bdd::unique_rehash(size_t new_size) {
  unique_.assign(new_size, 0);
  unique_count_ = 0;
  unique_tomb_ = 0;
  for (uint32_t i = 1; i < allocated_; ++i) {
    const Node& n = node(i);
    if (n.level == kTerminalLevel) continue;  // free slot
    unique_insert(i, key_hash(n.level, n.lo, n.hi));
  }
  // computed caches grow with the table (deterministic: depends only on node counts)
  if (and_cache_.size() < new_size / and_div_) and_cache_.assign(new_size / and_div_);
  if (ite_cache_.size() < new_size / ite_div_) ite_cache_.assign(new_size / ite_div_);
}

__attribute__((always_inline)) Bdd::Edge Bdd::mk(uint32_t level, Edge lo, Edge hi) {
  if (lo == hi) return lo;
  uint32_t neg = 0;
  if (hi & 1u) {  // canonical: regular high edge
    hi ^= 1u;
    lo ^= 1u;
    neg = 1;
  }
  uint64_t h = key_hash(level, lo, hi);
  uint32_t fp = (uint32_t)(h >> 32);
  const size_t mask = unique_.size() - 1;
  size_t s = h & mask;
  for (;; s = (s + 1) & mask) {
    const uint64_t slot = unique_[s];
    if (!slot) break;
    if ((uint32_t)(slot >> 32) == fp) {
      uint32_t i = (uint32_t)slot;  // a tombstone has index 0, whose level never matches
      const Node& n = node(i);
      if (n.level == level && n.lo == lo && n.hi == hi) return (i << 1) | neg;
    }
  }
  uint32_t i = alloc();
  node_mut(i) = {level, lo, hi, 0};
  ref_inc(lo);
  ref_inc(hi);
  if (reordering_) next_lower_.push_back(i);  // only swap_levels() creates nodes while reordering
  if (!reordering_ && (unique_count_ + unique_tomb_ + 1) * 10 > unique_.size() * 7) {
    unique_make_room(1);  // rehashes, re-inserting node i as well
  } else {
    // s is the first empty slot of the probe sequence, where unique_insert() would put it
    // (while reordering, swap_levels() reserved the room: a rehash now would see half-swapped keys)
    unique_[s] = ((h >> 32) << 32) | i;
    ++unique_count_;
  }
  return (i << 1) | neg;
}

Bdd::Edge Bdd::And(Edge f, Edge g) { return and_cache_.dense() ? and_impl<true>(f, g) : and_impl<false>(f, g); }

template <bool kDense>
Bdd::Edge Bdd::and_impl(Edge f, Edge g) {
  // Iterative Apply(AND): descend into the first cofactor pair, keep the second one in a frame.
  stack_.clear();
  Edge ret;
  for (;;) {
    // solve (f, g) directly, or push a frame for it and continue with its first cofactor pair
    if (f == ZERO || g == ZERO || f == (g ^ 1u)) {
      ret = ZERO;
    } else if (f == ONE || f == g) {
      ret = g;
    } else if (g == ONE) {
      ret = f;
    } else {
      if (f > g) std::swap(f, g);
      const Node& nf = node(f >> 1);
      const Node& ng = node(g >> 1);
      uint32_t slot = kNoSlot;
      bool hit = false;
      if (stack_.empty() || nf.aux > 1 || ng.aux > 1) {  // CUDD's rule (see bdd.hpp)
        slot = (uint32_t)(hash3(f, g, 0x5bd1e995u) & (and_cache_.size() - 1));
        if (++counters_.and_lookups + counters_.ite_lookups > work_limit_) throw_work_limit();
        const AndEntry& ce = kDense ? and_cache_.dense_get(slot) : and_cache_.get(slot);
        hit = ce.epoch == epoch_ && ce.f == f && ce.g == g;
        ret = ce.r;
      }
      if (!hit) {
        const uint32_t v = nf.level < ng.level ? nf.level : ng.level;
        Edge f0c, f1c, g0c, g1c;
        cofactors(f, v, &f0c, &f1c);
        cofactors(g, v, &g0c, &g1c);
        stack_.push_back(Frame{f, g, f1c, g1c, 0, v, slot, 0});
        f = f0c;
        g = g0c;
        continue;
      }
    }
    // hand ret to the pending frames: start their second cofactor pair, or finish them
    for (;;) {
      if (stack_.empty()) return ret;
      Frame& fr = stack_.back();
      if (fr.stage == 0) {
        fr.r0 = ret;
        fr.stage = 1;
        f = fr.f1;
        g = fr.g1;
        break;
      }
      ret = mk(fr.lvl, fr.r0, ret);
      const Frame& done = stack_.back();  // (mk does not touch stack_)
      if (done.slot != kNoSlot) {
        if constexpr (kDense) and_cache_.dense_put(done.slot, AndEntry{done.f, done.g, ret, epoch_});
        else and_cache_.put(done.slot, AndEntry{done.f, done.g, ret, epoch_});
      }
      stack_.pop_back();
    }
  }
}

Bdd::Edge Bdd::Ite(Edge f, Edge g, Edge h) {
  return ite_cache_.dense() ? ite_impl<true>(f, g, h) : ite_impl<false>(f, g, h);
}

template <bool kDense>
Bdd::Edge Bdd::ite_impl(Edge f, Edge g, Edge h) {
  // Terminal cases reduce to AND/OR; the general case recurses (iteratively) on cofactors.
  ite_stack_.clear();
  Edge ret;
  for (;;) {
    // standard simplifications
    if (f != ONE && f != ZERO) {
      if (g == f) g = ONE;
      else if (g == (f ^ 1u)) g = ZERO;
      if (h == f) h = ZERO;
      else if (h == (f ^ 1u)) h = ONE;
    }
    if (f == ONE) ret = g;
    else if (f == ZERO) ret = h;
    else if (g == h) ret = g;
    else if (g == ONE && h == ZERO) ret = f;
    else if (g == ZERO && h == ONE) ret = f ^ 1u;
    else if (h == ZERO) ret = And(f, g);
    else if (g == ZERO) ret = And(f ^ 1u, h);
    else if (g == ONE) ret = Or(f, h);
    else if (h == ONE) ret = Or(f ^ 1u, g);
    else {
      // normalise: f regular, g regular
      if (f & 1u) {
        f ^= 1u;
        std::swap(g, h);
      }
      uint32_t neg = 0;
      if (g & 1u) {
        g ^= 1u;
        h ^= 1u;
        neg = 1;
      }
      const uint32_t slot = (uint32_t)(hash3(f, g, h) & (ite_cache_.size() - 1));
      const IteEntry& ce = kDense ? ite_cache_.dense_get(slot) : ite_cache_.get(slot);
      if (++counters_.ite_lookups + counters_.and_lookups > work_limit_) throw_work_limit();
      if (ce.epoch == epoch_ && ce.f == f && ce.g == g && ce.h == h) {
        ret = ce.r ^ neg;
      } else {
        const uint32_t v = std::min({level(f), level(g), level(h)});
        Edge fa, fb, ga, gb, ha, hb;
        cofactors(f, v, &fa, &fb);
        cofactors(g, v, &ga, &gb);
        cofactors(h, v, &ha, &hb);
        ite_stack_.push_back(IteFrame{f, g, h, fb, gb, hb, 0, v, 0, neg});
        f = fa;
        g = ga;
        h = ha;
        continue;
      }
    }
    for (;;) {
      if (ite_stack_.empty()) return ret;
      IteFrame& fr = ite_stack_.back();
      if (fr.stage == 0) {
        fr.r0 = ret;
        fr.stage = 1;
        f = fr.f1;
        g = fr.g1;
        h = fr.h1;
        break;
      }
      const Edge r = mk(fr.lvl, fr.r0, ret);
      const IteFrame& done = ite_stack_.back();
      const uint32_t slot = (uint32_t)(hash3(done.f, done.g, done.h) & (ite_cache_.size() - 1));
      if constexpr (kDense) ite_cache_.dense_put(slot, IteEntry{done.f, done.g, done.h, r, epoch_, 0});
      else ite_cache_.put(slot, IteEntry{done.f, done.g, done.h, r, epoch_, 0});
      ret = r ^ done.neg;
      ite_stack_.pop_back();
    }
  }
}

Bdd::Edge Bdd::AtLeast(uint32_t k, std::vector<Edge> args) {
  const size_t n = args.size();
  if (k == 0) return ONE;
  if (k > n) return ZERO;
  // process the deepest arguments first (inner end of the ITE chain)
  std::stable_sort(args.begin(), args.end(), [&](Edge a, Edge b) { return level(a) < level(b); });
  // cur[j] = "at least j of args[i..n-1]"
  std::vector<Edge> cur(k + 1, ZERO), nxt(k + 1);
  cur[0] = ONE;
  for (size_t ii = n; ii-- > 0;) {
    nxt[0] = ONE;
    size_t remaining = n - ii;
    // only "at least j" with j >= k - ii is needed later (ii arguments remain above): the band
    const uint32_t lo = k > ii + 1 ? (uint32_t)(k - ii) : 1u;
    for (uint32_t j = 1; j < lo; ++j) nxt[j] = ZERO;  // never read
    for (uint32_t j = lo; j <= k; ++j) nxt[j] = j > remaining ? ZERO : Ite(args[ii], cur[j - 1], cur[j]);
    std::swap(cur, nxt);
  }
  return cur[k];
}

void Bdd::throw_work_limit() {
  work_limit_ = UINT64_MAX;  // once: a caller that catches it can continue without a limit
  throw BudgetExceeded("BDD work limit exceeded");
}

void Bdd::reset() {
  work_limit_ = UINT64_MAX;
  allocated_ = 1;
  free_head_ = 0;
  free_count_ = 0;
  // Cheap for small modules: a small unique table (it grows by rehashing), and the computed caches
  // are invalidated by a new epoch instead of being cleared (entries of older epochs never match,
  // so lookups behave exactly as with cleared caches; shrinking a vector writes nothing).
  unique_.assign(kInitUnique, 0);
  unique_count_ = 0;
  unique_tomb_ = 0;
  level2var_.clear();
  var2level_.clear();
  reordering_ = false;
  and_cache_.shrink(kInitAndCache);
  ite_cache_.shrink(kInitIteCache);
  next_epoch();
  gc_threshold_ = std::min<size_t>(1u << 20, std::max<size_t>(budget_ / 2, 1024));
}

void Bdd::gc(const std::vector<Edge>& roots) {
  // mark, recounting the references of the survivors (parent edges + occurrences in roots)
  std::vector<uint8_t> mark(allocated_, 0);
  mark[0] = 1;
  std::vector<uint32_t> st;
  auto visit = [&](Edge e) {
    const uint32_t i = e >> 1;
    if (!i) return;
    if (!mark[i]) {
      mark[i] = 1;
      node_mut(i).aux = 0;
      st.push_back(i);
    }
    ++node_mut(i).aux;
  };
  for (Edge r : roots) {
    visit(r);
    while (!st.empty()) {
      const Node n = node(st.back());
      st.pop_back();
      visit(n.lo);
      visit(n.hi);
    }
  }
  // sweep into the free list (descending so that low indices are reused first)
  free_head_ = 0;
  free_count_ = 0;
  for (uint32_t i = allocated_; i-- > 1;) {
    if (mark[i]) continue;
    Node& n = node_mut(i);
    n.level = kTerminalLevel;
    n.aux = free_head_;
    free_head_ = i;
    ++free_count_;
  }
  size_t size = kInitUnique;
  while (size * 7 < live_nodes() * 10 * 2) size *= 2;
  unique_rehash(std::max(size, unique_.size()));
  next_epoch();  // invalidate computed caches (keeping the entries of surviving nodes, as CUDD does,
             // made no measurable difference on the replay traces)
}

void Bdd::maybe_gc(const std::vector<Edge>& roots) {
  if (live_nodes() < gc_threshold_) return;
  gc(roots);
  gc_threshold_ = std::max<size_t>(std::min<size_t>(gc_threshold_, budget_ / 2), 2 * live_nodes());
  if (gc_threshold_ > budget_) gc_threshold_ = budget_;
}

// ---------------------------------------------------------------------------------------------
// Dynamic variable reordering: Rudell's sifting by adjacent level swaps.
//
// While reordering_, Node::aux is the exact reference count (parents among live nodes + occurrences
// in the caller's roots; set by gc()) and level_nodes_ lists the live nodes of each level, so that
// the size of the BDD is exactly live_nodes() after every swap.

void Bdd::reorder_begin(const std::vector<Edge>& roots) {
  gc(roots);  // afterwards every node in the arena is reachable from the roots, aux = its references
  reordering_ = true;
  level_nodes_.assign(num_vars(), {});
  for (uint32_t i = 1; i < allocated_; ++i) {
    uint32_t l = node(i).level;
    if (l != kTerminalLevel) level_nodes_[l].push_back(i);
  }
}

void Bdd::reorder_end() {
  reordering_ = false;
  std::vector<std::vector<uint32_t>>().swap(level_nodes_);
  std::vector<Dep>().swap(dep_);
  std::vector<uint32_t>().swap(next_upper_);
  std::vector<uint32_t>().swap(next_lower_);
  if (unique_tomb_) unique_rehash(unique_.size());
  next_epoch();  // freed node indices may be reused: invalidate the computed caches
}

void Bdd::free_node(uint32_t i) {
  Node& n = node_mut(i);
  n.level = kTerminalLevel;
  n.aux = free_head_;
  free_head_ = i;
  ++free_count_;
}

void Bdd::ref_dec(Edge e, uint32_t ylevel) {
  const uint32_t u = e >> 1;
  if (!u) return;
  Node& n = node_mut(u);
  if (--n.aux) return;
  // Only a node of the variable that moved up can die: its children are cofactors of the rewritten
  // parent and are referenced by the parent's new children, so the cascade stops after one level.
  if (n.level != ylevel) throw std::logic_error("BDD swap: unexpected dead node");
  const Edge lo = n.lo, hi = n.hi;
  unique_remove(u, key_hash(ylevel, lo, hi));
  free_node(u);
  for (Edge c : {lo, hi}) {
    const uint32_t cu = c >> 1;
    if (cu && --node_mut(cu).aux == 0) throw std::logic_error("BDD swap: unexpected dead grandchild");
  }
}

size_t Bdd::swap_levels(uint32_t i) {
  // Swap variable x (level i) with y (level i+1). A node f of x whose children do not involve y
  // simply moves to level i+1; nodes of y move to level i. A node f = (x ? f1 : f0) with a y child is
  // rewritten in place as f = (y ? g1 : g0) with g0 = (x ? f10 : f00), g1 = (x ? f11 : f01), so every
  // edge to f keeps its function. Complement edges: f1 is regular, hence f11 and g1 are regular and
  // f stays canonical without changing the polarity of the edges pointing to it.
  const uint32_t x = level2var_[i], y = level2var_[i + 1];
  std::vector<uint32_t>& X = level_nodes_[i];
  std::vector<uint32_t>& Y = level_nodes_[i + 1];
  const size_t work = X.size() + Y.size() + 1;
  dep_.clear();
  next_lower_.clear();
  for (uint32_t f : X) {
    const Node& n = node(f);
    const bool l = level(n.lo) == i + 1, h = level(n.hi) == i + 1;
    if (!l && !h) {
      next_lower_.push_back(f);
      continue;
    }
    Dep d{f, n.lo, n.hi, 0, 0, 0, 0};
    cofactors(n.lo, i + 1, &d.f00, &d.f01);
    cofactors(n.hi, i + 1, &d.f10, &d.f11);
    dep_.push_back(d);
  }
  if (dep_.empty()) {  // x and y do not interact here: only the levels change
    level2var_[i] = y;
    level2var_[i + 1] = x;
    var2level_[x] = i + 1;
    var2level_[y] = i;
    for (uint32_t u : Y) node_mut(u).level = i;
    for (uint32_t u : X) node_mut(u).level = i + 1;
    X.swap(Y);
    return work;
  }
  // inserts below: each f again, and at most two new nodes per f. Any rehash must happen now,
  // while every node still has its pre-swap key.
  unique_make_room(3 * dep_.size() + 1);
  for (const Dep& d : dep_) unique_remove(d.f, key_hash(i, d.f0, d.f1));
  level2var_[i] = y;
  level2var_[i + 1] = x;
  var2level_[x] = i + 1;
  var2level_[y] = i;
  for (uint32_t u : Y) node_mut(u).level = i;
  for (uint32_t u : next_lower_) node_mut(u).level = i + 1;
  for (const Dep& d : dep_) {
    const Edge g0 = mk(i + 1, d.f00, d.f10);  // new nodes are appended to next_lower_ by mk()
    const Edge g1 = mk(i + 1, d.f01, d.f11);
    if (g1 & 1u) throw std::logic_error("BDD swap: complemented high edge");
    ref_inc(g0);
    ref_inc(g1);
    Node& n = node_mut(d.f);
    n.lo = g0;
    n.hi = g1;
    unique_insert(d.f, key_hash(i, g0, g1));
    ref_dec(d.f0, i);
    ref_dec(d.f1, i);
  }
  next_upper_.clear();
  for (uint32_t u : Y)
    if (node(u).level == i) next_upper_.push_back(u);  // skips dead (and reused) nodes of y
  for (const Dep& d : dep_) next_upper_.push_back(d.f);
  X.swap(next_upper_);
  Y.swap(next_lower_);
  return work;
}

void Bdd::sift_var(uint32_t v, const SiftOptions& opt, SiftStats& st, size_t work_limit) {
  const uint32_t last = num_vars() - 1;
  uint32_t cur = var2level_[v];
  size_t best = live_nodes();
  uint32_t best_level = cur;
  auto exhausted = [&] { return work_limit && st.work >= work_limit; };
  auto note = [&]() -> bool {  // false: stop moving in this direction
    const size_t s = live_nodes();
    if (s < best) {
      best = s;
      best_level = cur;
    }
    return (double)s <= opt.max_growth * (double)best;
  };
  auto down = [&](uint32_t target, bool track) {
    while (cur < target) {
      if (track && exhausted()) return;
      st.work += swap_levels(cur);
      ++st.swaps;
      ++cur;
      if (track && !note()) return;
    }
  };
  auto up = [&](uint32_t target, bool track) {
    while (cur > target) {
      if (track && exhausted()) return;
      st.work += swap_levels(cur - 1);
      ++st.swaps;
      --cur;
      if (track && !note()) return;
    }
  };
  if (last - cur < cur) {  // closer to the bottom: the short trip first
    down(last, true);
    up(0, true);
  } else {
    up(0, true);
    down(last, true);
  }
  if (cur < best_level) down(best_level, false);
  else up(best_level, false);
}

Bdd::SiftStats Bdd::sift(const std::vector<Edge>& roots, const SiftOptions& opt) {
  SiftStats st;
  reorder_begin(roots);
  st.before = live_nodes();
  const uint32_t n = num_vars();
  const size_t passes = opt.converge ? std::max<size_t>(opt.max_passes, 1) : 1;
  std::vector<uint32_t> vars;
  for (size_t pass = 0; pass < passes && n > 1; ++pass) {
    const size_t start = live_nodes();
    // largest levels first; ties by variable number (deterministic); empty levels are skipped
    vars.clear();
    for (uint32_t v = 0; v < n; ++v)
      if (!level_nodes_[var2level_[v]].empty()) vars.push_back(v);
    std::stable_sort(vars.begin(), vars.end(), [&](uint32_t a, uint32_t b) {
      return level_nodes_[var2level_[a]].size() > level_nodes_[var2level_[b]].size();
    });
    if (opt.max_vars && vars.size() > opt.max_vars) vars.resize(opt.max_vars);
    for (uint32_t v : vars) {
      if (opt.max_work && st.work >= opt.max_work) break;
      sift_var(v, opt, st, opt.max_work);
    }
    ++st.passes;
    if (live_nodes() >= start || (opt.max_work && st.work >= opt.max_work)) break;
  }
  st.after = live_nodes();
  reorder_end();
  return st;
}

size_t Bdd::reorder_to(const std::vector<Edge>& roots, const std::vector<uint32_t>& level_vars) {
  if (level_vars.size() != num_vars()) throw std::invalid_argument("reorder_to: not a permutation of the variables");
  std::vector<uint32_t> rank(num_vars(), UINT32_MAX);
  for (uint32_t l = 0; l < level_vars.size(); ++l) {
    if (level_vars[l] >= num_vars() || rank[level_vars[l]] != UINT32_MAX)
      throw std::invalid_argument("reorder_to: not a permutation of the variables");
    rank[level_vars[l]] = l;
  }
  reorder_begin(roots);
  size_t swaps = 0;
  // insertion sort by target rank: adjacent swaps only, a deterministic sequence
  for (uint32_t l = 1; l < num_vars(); ++l)
    for (uint32_t k = l; k > 0 && rank[level2var_[k - 1]] > rank[level2var_[k]]; --k) {
      swap_levels(k - 1);
      ++swaps;
    }
  reorder_end();
  return swaps;
}

void Bdd::swap_adjacent(const std::vector<Edge>& roots, uint32_t lvl) {
  ensure_vars(lvl + 2);
  reorder_begin(roots);
  swap_levels(lvl);
  reorder_end();
}

}  // namespace vibefta
