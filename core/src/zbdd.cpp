#include "vibefta/zbdd.hpp"

#include <algorithm>
#include <string>

namespace vibefta {

namespace {
inline uint64_t mix(uint64_t x) {
  x ^= x >> 33;
  x *= 0xff51afd7ed558ccdULL;
  x ^= x >> 33;
  x *= 0xc4ceb9fe1a85ec53ULL;
  x ^= x >> 33;
  return x;
}
inline uint64_t h3(uint32_t a, uint32_t b, uint32_t c) {
  return mix(((uint64_t)a << 32 | b) ^ ((uint64_t)c * 0x9E3779B97F4A7C15ULL));
}
}  // namespace

Zbdd::Zbdd(size_t budget) : budget_(budget) {
  nodes_.push_back({kTerminal, 0, 0});  // EMPTY
  nodes_.push_back({kTerminal, 1, 1});  // BASE
  unique_.assign(1u << 16, 0);
  cache_.assign(1u << 16, CacheEntry{0, 0, 0, 0});
}

void Zbdd::rehash() {
  unique_.assign(unique_.size() * 2, 0);
  unique_count_ = 0;
  size_t mask = unique_.size() - 1;
  for (uint32_t i = 2; i < nodes_.size(); ++i) {
    uint64_t h = h3(nodes_[i].var, nodes_[i].lo, nodes_[i].hi);
    size_t s = h & mask;
    while (unique_[s]) s = (s + 1) & mask;
    unique_[s] = ((h >> 32) << 32) | i;
    ++unique_count_;
  }
  if (cache_.size() < unique_.size() / 2) cache_.assign(unique_.size() / 2, CacheEntry{0, 0, 0, 0});
}

Zbdd::Ref Zbdd::mk(uint32_t var, Ref lo, Ref hi) {
  if (hi == EMPTY) return lo;  // zero suppression
  uint64_t h = h3(var, lo, hi);
  uint32_t fp = (uint32_t)(h >> 32);
  size_t mask = unique_.size() - 1;
  for (size_t s = h & mask;; s = (s + 1) & mask) {
    uint64_t slot = unique_[s];
    if (!slot) break;
    if ((uint32_t)(slot >> 32) == fp) {
      uint32_t i = (uint32_t)slot;
      if (nodes_[i].var == var && nodes_[i].lo == lo && nodes_[i].hi == hi) return i;
    }
  }
  if (nodes_.size() >= budget_) throw BudgetExceeded("ZBDD node budget of " + std::to_string(budget_) + " nodes exceeded");
  uint32_t i = (uint32_t)nodes_.size();
  nodes_.push_back({var, lo, hi});
  if ((unique_count_ + 1) * 10 > unique_.size() * 7) {
    rehash();
  } else {
    size_t s = h & mask;
    while (unique_[s]) s = (s + 1) & mask;
    unique_[s] = ((uint64_t)fp << 32) | i;
    ++unique_count_;
  }
  return i;
}

Zbdd::Ref Zbdd::Union(Ref a, Ref b) { return apply(OpUnion, a, b); }
Zbdd::Ref Zbdd::Without(Ref p, Ref q) { return apply(OpWithout, p, q); }
Zbdd::Ref Zbdd::Product(Ref a, Ref b) { return apply(OpProduct, a, b); }

Zbdd::Ref Zbdd::apply(Op op0, Ref a0, Ref b0) {
  // Iterative evaluation of the recursive definitions. A frame computes op(a, b); it may need up
  // to three sub-results (r[0..2]) before combining.
  struct Frame {
    uint32_t op;
    Ref a, b;
    uint32_t v;
    uint8_t stage;
    Ref r[3];
  };
  std::vector<Frame> st;
  st.push_back({op0, a0, b0, 0, 0, {0, 0, 0}});
  Ref ret = EMPTY;
  const size_t cmask_init = cache_.size() - 1;
  (void)cmask_init;
  auto push = [&](uint32_t op, Ref a, Ref b) { st.push_back({op, a, b, 0, 0, {0, 0, 0}}); };
  while (!st.empty()) {
    size_t top = st.size() - 1;
    Frame f = st[top];  // copy (vector may reallocate on push)
    const size_t cmask = cache_.size() - 1;
    if (f.stage == 0) {
      Ref a = f.a, b = f.b;
      // terminal cases
      bool done = true;
      switch (f.op) {
        case OpUnion:
          if (a == EMPTY) ret = b;
          else if (b == EMPTY || a == b) ret = a;
          else done = false;
          if (!done && a > b) std::swap(a, b);
          break;
        case OpWithout:
          if (b == EMPTY) ret = a;
          else if (a == EMPTY || b == BASE || a == b) ret = EMPTY;
          else done = false;
          break;
        case OpProduct:
          if (a == EMPTY || b == EMPTY) ret = EMPTY;
          else if (a == BASE) ret = b;
          else if (b == BASE) ret = a;
          else done = false;
          if (!done && a > b) std::swap(a, b);
          break;
      }
      if (done) {
        st.pop_back();
        continue;
      }
      CacheEntry& ce = cache_[h3(a, b, f.op) & cmask];
      if (ce.op == f.op && ce.a == a && ce.b == b) {
        ret = ce.r;
        st.pop_back();
        continue;
      }
      uint32_t va = nodes_[a].var, vb = nodes_[b].var;
      st[top].a = a;
      st[top].b = b;
      st[top].stage = 1;
      // decide the first sub-problem
      if (f.op == OpWithout) {
        if (va < vb) {  // b has no set with va
          st[top].v = va;
          push(OpWithout, nodes_[a].lo, b);
        } else if (va > vb) {  // sets of b containing vb cannot be subsets of a's sets
          st[top].v = kTerminal;  // marker: pass-through result
          push(OpWithout, a, nodes_[b].lo);
        } else {
          st[top].v = va;
          push(OpWithout, nodes_[a].lo, nodes_[b].lo);
        }
      } else {
        uint32_t v = std::min(va, vb);
        st[top].v = v;
        Ref alo = va == v ? nodes_[a].lo : a, blo = vb == v ? nodes_[b].lo : b;
        push(f.op, alo, blo);
      }
      continue;
    }
    // stage >= 1: one more sub-result available in ret
    Frame& fr = st[top];
    const Ref a = fr.a, b = fr.b;
    const uint32_t va = nodes_[a].var, vb = nodes_[b].var;
    if (fr.op == OpWithout) {
      if (fr.v == kTerminal) {  // va > vb: result is the sub-result
        Ref r = ret;
        cache_[h3(a, b, fr.op) & cmask] = {a, b, fr.op, r};
        st.pop_back();
        ret = r;
        continue;
      }
      if (fr.stage == 1) {
        fr.r[0] = ret;  // lo part
        fr.stage = 2;
        Ref ahi = nodes_[a].hi;
        if (va < vb) push(OpWithout, ahi, b);
        else push(OpWithout, ahi, nodes_[b].hi);  // inner: Without(a.hi, b.hi)
        continue;
      }
      if (fr.stage == 2 && va == vb) {
        fr.stage = 3;
        push(OpWithout, ret, nodes_[b].lo);  // outer: Without(inner, b.lo)
        continue;
      }
      Ref r = mk(fr.v, fr.r[0], ret);
      Frame& f2 = st[top];
      cache_[h3(f2.a, f2.b, f2.op) & (cache_.size() - 1)] = {f2.a, f2.b, f2.op, r};
      st.pop_back();
      ret = r;
      continue;
    }
    // Union / Product
    const uint32_t v = fr.v;
    const bool in_a = va == v, in_b = vb == v;
    if (fr.op == OpUnion) {
      if (fr.stage == 1) {
        fr.r[0] = ret;
        fr.stage = 2;
        Ref ahi = in_a ? nodes_[a].hi : EMPTY, bhi = in_b ? nodes_[b].hi : EMPTY;
        push(OpUnion, ahi, bhi);
        continue;
      }
      Ref r = mk(v, fr.r[0], ret);
      Frame& f2 = st[top];
      cache_[h3(f2.a, f2.b, f2.op) & (cache_.size() - 1)] = {f2.a, f2.b, f2.op, r};
      st.pop_back();
      ret = r;
      continue;
    }
    // Product: lo = P(a0, b0); hi = P(a1, b) if only a has v; P(a, b1) if only b; else
    // P(a1,b1) ∪ P(a1,b0) ∪ P(a0,b1)
    if (fr.stage == 1) {
      fr.r[0] = ret;
      fr.stage = 2;
      if (in_a && !in_b) push(OpProduct, nodes_[a].hi, b);
      else if (!in_a && in_b) push(OpProduct, a, nodes_[b].hi);
      else push(OpProduct, nodes_[a].hi, nodes_[b].hi);
      continue;
    }
    if (in_a && in_b) {
      if (fr.stage == 2) {
        fr.r[1] = ret;
        fr.stage = 3;
        push(OpProduct, nodes_[a].hi, nodes_[b].lo);
        continue;
      }
      if (fr.stage == 3) {
        fr.r[1] = Union(fr.r[1], ret);  // separate apply() call: own stack
        Frame& f3 = st[top];
        f3.stage = 4;
        push(OpProduct, nodes_[f3.a].lo, nodes_[f3.b].hi);
        continue;
      }
      Ref hi = Union(st[top].r[1], ret);
      Frame& f4 = st[top];
      Ref r = mk(f4.v, f4.r[0], hi);
      cache_[h3(f4.a, f4.b, f4.op) & (cache_.size() - 1)] = {f4.a, f4.b, f4.op, r};
      st.pop_back();
      ret = r;
      continue;
    }
    Ref r = mk(v, fr.r[0], ret);
    Frame& f2 = st[top];
    cache_[h3(f2.a, f2.b, f2.op) & (cache_.size() - 1)] = {f2.a, f2.b, f2.op, r};
    st.pop_back();
    ret = r;
  }
  return ret;
}

}  // namespace vibefta
