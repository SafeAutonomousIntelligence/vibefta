#include "vibefta/mcs.hpp"

#include <algorithm>
#include <queue>

namespace vibefta {

std::string to_decimal(unsigned __int128 v) {
  if (v == 0) return "0";
  std::string s;
  while (v) {
    s.push_back(char('0' + (int)(v % 10)));
    v /= 10;
  }
  std::reverse(s.begin(), s.end());
  return s;
}

CutSets minimal_cut_sets(const Compiled& c, size_t root, const std::vector<double>& p, const McsOptions& opt) {
  CutSets out;
  const ValueRef& rr = c.roots.at(root);
  Zbdd z(opt.node_budget);
  const size_t M = c.modules.size();

  // value of every module at "all atoms working" (decides the substitution rule)
  std::vector<uint8_t> empty_true(M, 0);
  for (size_t mi = 0; mi < M; ++mi) {
    const auto& cm = c.modules[mi];
    const Circuit& ci = cm.circuit;
    std::vector<uint8_t> val(ci.size(), 0);
    val[0] = 1;
    for (size_t i = 1; i < ci.size(); ++i) {
      const ValueRef& in = cm.inputs[ci.var[i]];
      bool x = in.kind == ValueRef::Module ? empty_true[in.index] != 0 : false;
      uint32_t e = x ? ci.hi[i] : ci.lo[i];
      val[i] = val[e >> 1] ^ (uint8_t)(e & 1u);
    }
    uint32_t e0 = ci.outputs[0];
    empty_true[mi] = val[e0 >> 1] ^ (uint8_t)(e0 & 1u);
  }

  // global ZBDD variable order: per-module slot orders concatenated, sub-module blocks in place
  std::vector<std::vector<uint32_t>> level(M);
  std::vector<uint32_t> level_atom;
  std::vector<uint8_t> placed(M, 0);
  if (rr.kind == ValueRef::Module) {
    std::vector<std::pair<uint32_t, uint32_t>> st{{rr.index, 0}};
    placed[rr.index] = 1;
    for (size_t mi = 0; mi < M; ++mi) level[mi].assign(c.modules[mi].inputs.size(), Zbdd::kTerminal);
    while (!st.empty()) {
      auto& [mi, s] = st.back();
      const auto& ins = c.modules[mi].inputs;
      if (s >= ins.size()) {
        st.pop_back();
        continue;
      }
      const ValueRef& in = ins[s++];
      if (in.kind == ValueRef::Atom) {
        level[mi][s - 1] = (uint32_t)level_atom.size();
        level_atom.push_back(in.index);
      } else if (!placed[in.index]) {
        placed[in.index] = 1;
        st.push_back({in.index, 0});
      }
    }
  }

  // minsol per module edge, iterative, memo on signed edges
  std::vector<std::vector<Zbdd::Ref>> memo(M);
  std::vector<Zbdd::Ref> module_z(M, Zbdd::EMPTY);
  auto minsol = [&](size_t mi, uint32_t edge) -> Zbdd::Ref {
    const auto& cm = c.modules[mi];
    const Circuit& ci = cm.circuit;
    auto& mm = memo[mi];
    if (mm.empty()) mm.assign(2 * ci.size(), UINT32_MAX);
    struct Frame {
      uint32_t e;
      uint8_t stage;
      Zbdd::Ref k0;
    };
    std::vector<Frame> st{{edge, 0, 0}};
    Zbdd::Ref ret = Zbdd::EMPTY;
    while (!st.empty()) {
      Frame& f = st.back();
      const uint32_t n = f.e >> 1, cpl = f.e & 1u;
      if (f.stage == 0) {
        if (n == 0) {
          ret = cpl ? Zbdd::EMPTY : Zbdd::BASE;
          st.pop_back();
          continue;
        }
        if (mm[f.e] != UINT32_MAX) {
          ret = mm[f.e];
          st.pop_back();
          continue;
        }
      }
      const uint32_t slot = ci.var[n];
      const ValueRef& in = cm.inputs[slot];
      const bool swap = in.kind == ValueRef::Module && empty_true[in.index];
      uint32_t f1 = ci.hi[n] ^ cpl, f0 = ci.lo[n] ^ cpl;
      if (swap) std::swap(f1, f0);  // variable M' = not M
      if (f.stage == 0) {
        f.stage = 1;
        st.push_back({f0, 0, 0});
        continue;
      }
      if (f.stage == 1) {
        f.k0 = ret;
        f.stage = 2;
        st.push_back({f1, 0, 0});
        continue;
      }
      Zbdd::Ref k0 = f.k0, k1 = ret;
      Zbdd::Ref r = z.Without(k1, k0);
      Zbdd::Ref res;
      if (in.kind == ValueRef::Atom) res = z.mk(level[mi][slot], k0, r);
      else res = z.Union(k0, z.Product(module_z[in.index], r));
      mm[f.e] = res;
      st.pop_back();
      ret = res;
    }
    return ret;
  };

  Zbdd::Ref fam = Zbdd::EMPTY;
  switch (rr.kind) {
    case ValueRef::Constant: fam = rr.constant_true ? Zbdd::BASE : Zbdd::EMPTY; break;
    case ValueRef::Atom:
      level_atom.push_back(rr.index);
      fam = rr.negated ? Zbdd::BASE : z.mk(0, Zbdd::EMPTY, Zbdd::BASE);
      break;
    case ValueRef::Module: {
      // sub-modules first (modules are stored children before parents)
      for (size_t mi = 0; mi < rr.index; ++mi) {
        if (!placed[mi]) continue;
        uint32_t e = c.modules[mi].circuit.outputs[0] ^ (empty_true[mi] ? 1u : 0u);
        module_z[mi] = minsol(mi, e);
      }
      uint32_t e = c.modules[rr.index].circuit.outputs[rr.output] ^ (rr.negated ? 1u : 0u);
      fam = minsol(rr.index, e);
      break;
    }
  }
  out.zbdd_nodes = z.size();

  // counts, rare-event sum, order histogram (DP over the ZBDD, children before parents)
  const size_t Z = z.size();
  std::vector<unsigned __int128> cnt(Z, 0);
  std::vector<double> rea(Z, 0.0), maxp(Z, 0.0);
  std::vector<uint32_t> order;  // reachable nodes in post-order
  {
    std::vector<uint8_t> seen(Z, 0);
    std::vector<std::pair<uint32_t, uint8_t>> st{{fam, 0}};
    while (!st.empty()) {
      auto& [u, s] = st.back();
      if (u < 2 || (s == 0 && seen[u])) {
        if (u < 2 && !seen[u]) {
          seen[u] = 1;
          order.push_back(u);
        }
        st.pop_back();
        continue;
      }
      if (s == 0) {
        seen[u] = 1;
        s = 1;
        st.push_back({z.node(u).lo, 0});
        continue;
      }
      if (s == 1) {
        s = 2;
        st.push_back({z.node(u).hi, 0});
        continue;
      }
      order.push_back(u);
      st.pop_back();
    }
  }
  const bool histogram = Z <= 4'000'000;
  const size_t kMaxOrder = 64;
  std::vector<std::vector<double>> hist(histogram ? Z : 0);
  for (uint32_t u : order) {
    if (u == Zbdd::EMPTY) {
      cnt[u] = 0;
      rea[u] = 0;
      maxp[u] = -1;
      if (histogram) hist[u] = {};
      continue;
    }
    if (u == Zbdd::BASE) {
      cnt[u] = 1;
      rea[u] = 1;
      maxp[u] = 1;
      if (histogram) hist[u] = {1.0};
      continue;
    }
    const auto& nd = z.node(u);
    double pv = p[level_atom[nd.var]];
    cnt[u] = cnt[nd.lo] + cnt[nd.hi];
    rea[u] = rea[nd.lo] + pv * rea[nd.hi];
    maxp[u] = std::max(maxp[nd.lo], maxp[nd.hi] < 0 ? -1.0 : pv * maxp[nd.hi]);
    if (histogram) {
      const auto& a = hist[nd.lo];
      const auto& b = hist[nd.hi];
      std::vector<double> h(std::min(kMaxOrder, std::max(a.size(), b.size() + 1)), 0.0);
      for (size_t k = 0; k < a.size() && k < h.size(); ++k) h[k] += a[k];
      for (size_t k = 0; k < b.size() && k + 1 < h.size(); ++k) h[k + 1] += b[k];
      hist[u] = std::move(h);
    }
  }
  out.count = cnt[fam];
  out.rare_event = rea[fam];
  if (histogram) out.by_order = hist[fam];

  // most probable cut sets: best-first search with the max-probability bound
  struct Item {
    double bound, prob;
    uint32_t node;
    int32_t path;  // index into path arena (-1 = empty)
    uint64_t seq;  // insertion order: a total order, so ties pop identically with every standard library
    bool operator<(const Item& o) const { return bound < o.bound || (bound == o.bound && seq > o.seq); }
  };
  uint64_t seq = 0;
  std::vector<std::pair<int32_t, uint32_t>> arena;  // (parent, atom)
  std::priority_queue<Item> pq;
  if (fam != Zbdd::EMPTY && maxp[fam] >= opt.cutoff) pq.push({maxp[fam], 1.0, fam, -1, seq++});
  size_t pops = 0;
  while (!pq.empty() && out.top.size() < opt.top_k && pops < 50'000'000) {
    Item it = pq.top();
    pq.pop();
    ++pops;
    if (it.node == Zbdd::BASE) {
      CutSets::Set s;
      s.p = it.prob;
      for (int32_t k = it.path; k >= 0; k = arena[k].first) s.atoms.push_back(arena[k].second);
      std::reverse(s.atoms.begin(), s.atoms.end());
      out.top.push_back(std::move(s));
      continue;
    }
    const auto& nd = z.node(it.node);
    double pv = p[level_atom[nd.var]];
    if (nd.lo != Zbdd::EMPTY && it.prob * maxp[nd.lo] >= opt.cutoff)
      pq.push({it.prob * maxp[nd.lo], it.prob, nd.lo, it.path, seq++});
    if (nd.hi != Zbdd::EMPTY && it.prob * pv * maxp[nd.hi] >= opt.cutoff) {
      arena.push_back({it.path, level_atom[nd.var]});
      pq.push({it.prob * pv * maxp[nd.hi], it.prob * pv, nd.hi, (int32_t)arena.size() - 1, seq++});
    }
  }
  return out;
}

}  // namespace vibefta
