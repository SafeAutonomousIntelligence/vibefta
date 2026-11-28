// fta — module-local static variable orders. See pdag_order.hpp.
//
// Every heuristic is structural (graph only, never probabilities), deterministic (ties are broken
// by the canonical depth-first rank of the inputs, never by addresses or hash order) and iterative.
#include "pdag_order.hpp"

#include <algorithm>
#include <cstddef>
#include <queue>
#include <tuple>

namespace vibefta {

const char* PdagOptions::order_name(Order o) {
  switch (o) {
    case Order::Dfs: return "dfs";
    case Order::DfsSharedFirst: return "dfs-shared-first";
    case Order::Force: return "force";
    case Order::DfsHeavy: return "dfs-heavy";
    case Order::DfsLight: return "dfs-light";
    case Order::Dwa: return "dwa";
    case Order::ForceSpan: return "force-span";
    case Order::Sloan: return "sloan";
    case Order::Level: return "level";
    case Order::Topo: return "topo";
    case Order::MinSpan: return "min-span";
    case Order::RSloan: return "rsloan";
    case Order::RSloanSpan: return "rsloan-span";
  }
  return "?";
}

std::vector<PdagOptions::Order> PdagOptions::all_orders() {
  return {Order::Dfs,      Order::DfsSharedFirst, Order::Force,     Order::DfsHeavy, Order::DfsLight,
          Order::Dwa,      Order::ForceSpan,      Order::Sloan,     Order::Level,
          Order::Topo,     Order::MinSpan,        Order::RSloan,    Order::RSloanSpan};
}

bool PdagOptions::parse_order(const std::string& name, Order& o) {
  for (Order c : all_orders())
    if (name == order_name(c)) {
      o = c;
      return true;
    }
  return false;
}

namespace order {

using Order = PdagOptions::Order;

bool is_local(Order o) {
  return o != Order::Dfs && o != Order::DfsSharedFirst && o != Order::Force && o != Order::Topo;
}

namespace {

struct View {
  const ModuleGraph& g;
  uint32_t I, G, N;
  explicit View(const ModuleGraph& mg)
      : g(mg), I(mg.n_inputs), G((uint32_t)mg.args.size()), N(mg.n_inputs + (uint32_t)mg.args.size()) {}
  bool gate(uint32_t v) const { return v >= I; }
  const std::vector<uint32_t>& args(uint32_t v) const { return g.args[v - I]; }
};

/// Depth-first from the outputs; the children of a gate are visited in the order given by
/// `kids[gate - I]`. Returns the inputs in first-visit order (iterative).
std::vector<uint32_t> dfs_inputs(const View& v, const std::vector<std::vector<uint32_t>>& kids) {
  std::vector<uint32_t> out;
  out.reserve(v.I);
  std::vector<uint8_t> seen(v.N, 0);
  std::vector<std::pair<uint32_t, size_t>> st;
  for (uint32_t r : v.g.outputs) {
    if (seen[r]) continue;
    seen[r] = 1;
    if (!v.gate(r)) {
      out.push_back(r);
      continue;
    }
    st.push_back({r, 0});
    while (!st.empty()) {
      auto& [u, i] = st.back();
      const auto& ch = kids[u - v.I];
      if (i == ch.size()) {
        st.pop_back();
        continue;
      }
      uint32_t c = ch[i++];
      if (seen[c]) continue;
      seen[c] = 1;
      if (v.gate(c)) st.push_back({c, 0});
      else out.push_back(c);
    }
  }
  // inputs not reachable from the outputs cannot occur, but keep the result a permutation
  for (uint32_t x = 0; x < v.I; ++x)
    if (!seen[x]) out.push_back(x);
  return out;
}

/// Bouissou, Bruyère & Rauzy, "BDD based fault-tree processing: a comparison of variable ordering
/// heuristics", ESREL 1997 (heuristics of Aralia; also Rauzy, RESS 40, 1993): depth-first
/// traversal in which the arguments of each gate are sorted by their weight, the number of leaves
/// of the sub-tree (shared sub-graphs are counted once per occurrence, as in the tree expansion).
std::vector<uint32_t> dfs_weighted(const View& v, bool heavy_first) {
  std::vector<double> w(v.N, 1.0);
  for (uint32_t g = v.I; g < v.N; ++g) {
    double s = 0;
    for (uint32_t c : v.args(g)) s += w[c];
    w[g] = s;
  }
  std::vector<std::vector<uint32_t>> kids(v.G);
  for (uint32_t g = 0; g < v.G; ++g) {
    kids[g] = v.g.args[g];
    std::stable_sort(kids[g].begin(), kids[g].end(),
                     [&](uint32_t a, uint32_t b) { return heavy_first ? w[a] > w[b] : w[a] < w[b]; });
  }
  return dfs_inputs(v, kids);
}

/// Depth-first with the arguments that have more parents (inside the module) first: the local
/// counterpart of Order::DfsSharedFirst, used as a starting point of ForceSpan.
std::vector<uint32_t> dfs_shared(const View& v) {
  std::vector<uint32_t> pc(v.N, 0);
  for (uint32_t g = 0; g < v.G; ++g)
    for (uint32_t c : v.g.args[g]) ++pc[c];
  std::vector<std::vector<uint32_t>> kids(v.G);
  for (uint32_t g = 0; g < v.G; ++g) {
    kids[g] = v.g.args[g];
    std::stable_sort(kids[g].begin(), kids[g].end(), [&](uint32_t a, uint32_t b) { return pc[a] > pc[b]; });
  }
  return dfs_inputs(v, kids);
}

/// Total cone span of an input order: for every gate, (last - first) position of the inputs below
/// it. It is the sum over the levels of the number of gates that are "open" (partly decided) there,
/// i.e. the cut-width profile that bounds the BDD width (MINCE, Aloul, Markov & Sakallah, 2001).
int64_t cone_span(const View& v, const std::vector<uint32_t>& rank, std::vector<uint32_t>& lo,
                  std::vector<uint32_t>& hi) {
  int64_t span = 0;
  for (uint32_t x = 0; x < v.I; ++x) lo[x] = hi[x] = rank[x];
  for (uint32_t g = v.I; g < v.N; ++g) {
    uint32_t a = UINT32_MAX, b = 0;
    for (uint32_t c : v.args(g)) {
      a = std::min(a, lo[c]);
      b = std::max(b, hi[c]);
    }
    if (a == UINT32_MAX) a = b = 0;
    lo[g] = a;
    hi[g] = b;
    span += (int64_t)b - (int64_t)a;
  }
  return span;
}

/// Aloul, Markov & Sakallah, "FORCE: a fast and easy-to-implement variable-ordering heuristic",
/// GLSVLSI 2003, on the hypergraph with one hyperedge per gate ({gate} + its arguments) and every
/// node (input or gate) a vertex. Each iteration moves every vertex to the mean centre of gravity of
/// its hyperedges and re-ranks; the iterate with the smallest total cone span is kept (Aloul et al.
/// stop when the span no longer decreases; MINCE uses the same span objective). Multi-start from
/// four depth-first orders (canonical, shared-first, heavy-first, light-first); every start order is
/// itself a candidate, so the result is never worse than DFS on the span objective.
std::vector<uint32_t> force_span(const View& v) {
  std::vector<std::vector<uint32_t>> starts{dfs_inputs(v, v.g.args), dfs_shared(v), dfs_weighted(v, true),
                                            dfs_weighted(v, false)};
  std::vector<uint32_t> lo(v.N), hi(v.N), rank(v.I);
  // number of hyperedges of each vertex: its own (gates) + one per parent occurrence
  std::vector<double> deg(v.N, 0.0);
  for (uint32_t g = v.I; g < v.N; ++g) {
    deg[g] += 1;
    for (uint32_t c : v.args(g)) deg[c] += 1;
  }
  std::vector<uint32_t> best;
  int64_t best_span = INT64_MAX;
  auto consider = [&](const std::vector<uint32_t>& ord) {
    for (uint32_t r = 0; r < v.I; ++r) rank[ord[r]] = r;
    int64_t s = cone_span(v, rank, lo, hi);
    if (s < best_span) {
      best_span = s;
      best = ord;
    }
    return s;
  };
  // the cost of one iteration is O(N log N + edges); bound the total work on huge modules
  size_t edges = 0;
  for (auto& a : v.g.args) edges += a.size();
  const size_t work = (size_t)v.N * 20 + edges;
  const int max_iter = (int)std::clamp<size_t>((size_t)50000000 / std::max<size_t>(work, 1) / starts.size(), 2, 50);
  std::vector<double> x(v.N), cog(v.G), acc(v.N);
  std::vector<uint32_t> verts(v.N), ord;
  for (const auto& start : starts) {
    int64_t cur = consider(start);
    // initial positions: inputs by the start order, gates at the mean of their arguments
    for (uint32_t r = 0; r < v.I; ++r) x[start[r]] = (double)r;
    for (uint32_t g = v.I; g < v.N; ++g) {
      double s = 0;
      for (uint32_t c : v.args(g)) s += x[c];
      x[g] = v.args(g).empty() ? 0.0 : s / (double)v.args(g).size();
    }
    for (uint32_t u = 0; u < v.N; ++u) verts[u] = u;
    std::stable_sort(verts.begin(), verts.end(), [&](uint32_t a, uint32_t b) { return x[a] < x[b]; });
    for (uint32_t r = 0; r < v.N; ++r) x[verts[r]] = (double)r;
    int stall = 0;
    for (int it = 0; it < max_iter && stall < 3; ++it) {
      for (uint32_t g = v.I; g < v.N; ++g) {
        double s = x[g];
        for (uint32_t c : v.args(g)) s += x[c];
        cog[g - v.I] = s / (double)(1 + v.args(g).size());
      }
      std::fill(acc.begin(), acc.end(), 0.0);
      for (uint32_t g = v.I; g < v.N; ++g) {
        double c0 = cog[g - v.I];
        acc[g] += c0;
        for (uint32_t c : v.args(g)) acc[c] += c0;
      }
      for (uint32_t u = 0; u < v.N; ++u)
        if (deg[u] > 0) x[u] = acc[u] / deg[u];
      // verts holds the previous ranking: a stable sort breaks ties by it
      std::stable_sort(verts.begin(), verts.end(), [&](uint32_t a, uint32_t b) { return x[a] < x[b]; });
      for (uint32_t r = 0; r < v.N; ++r) x[verts[r]] = (double)r;
      ord.clear();
      for (uint32_t u : verts)
        if (!v.gate(u)) ord.push_back(u);
      int64_t s = consider(ord);
      if (s < cur) {
        cur = s;
        stall = 0;
      } else {
        ++stall;
      }
    }
  }
  return best;
}

/// Minato, Ishiura & Yajima, "Shared binary decision diagram with attributed edges for efficient
/// Boolean function manipulation", DAC 1990: dynamic weight assignment (DWA). Every output gets
/// weight 1; a gate splits its weight equally among its (live) arguments and weights add up at
/// shared nodes; the input with the largest weight comes next in the order; it is then removed
/// together with the gates that no longer depend on any remaining input, and the weights are
/// recomputed. On very large modules several inputs are taken per round (bounded total work).
std::vector<uint32_t> dwa(const View& v) {
  std::vector<uint32_t> dfs = dfs_inputs(v, v.g.args), drank(v.I);
  for (uint32_t r = 0; r < v.I; ++r) drank[dfs[r]] = r;
  size_t edges = 0;
  for (auto& a : v.g.args) edges += a.size();
  const size_t work = (size_t)v.N + edges;
  const size_t rounds = std::max<size_t>(1, (size_t)50000000 / std::max<size_t>(work, 1));
  const size_t batch = std::max<size_t>(1, (v.I + rounds - 1) / rounds);
  std::vector<uint8_t> live(v.N, 1), removed(v.I, 0);
  std::vector<double> w(v.N);
  std::vector<uint32_t> nlive(v.G), out, cand;
  out.reserve(v.I);
  while (out.size() < v.I) {
    // liveness bottom-up (children before parents)
    for (uint32_t x = 0; x < v.I; ++x) live[x] = !removed[x];
    for (uint32_t g = v.I; g < v.N; ++g) {
      uint32_t k = 0;
      for (uint32_t c : v.args(g)) k += live[c];
      nlive[g - v.I] = k;
      live[g] = k > 0;
    }
    // weights top-down (parents before children)
    std::fill(w.begin(), w.end(), 0.0);
    for (uint32_t o : v.g.outputs)
      if (live[o]) w[o] += 1.0;
    for (uint32_t g = v.N; g-- > v.I;) {
      if (!live[g] || w[g] == 0.0) continue;
      double share = w[g] / (double)nlive[g - v.I];
      for (uint32_t c : v.args(g))
        if (live[c]) w[c] += share;
    }
    cand.clear();
    for (uint32_t x = 0; x < v.I; ++x)
      if (!removed[x]) cand.push_back(x);
    size_t take = std::min(batch, cand.size());
    std::partial_sort(cand.begin(), cand.begin() + (ptrdiff_t)take, cand.end(), [&](uint32_t a, uint32_t b) {
      return w[a] != w[b] ? w[a] > w[b] : drank[a] < drank[b];
    });
    for (size_t k = 0; k < take; ++k) {
      removed[cand[k]] = 1;
      out.push_back(cand[k]);
    }
  }
  return out;
}

/// Malik, Wang, Brayton & Sangiovanni-Vincentelli, "Logic verification using binary decision
/// diagrams in a logic synthesis environment", ICCAD 1988: inputs ordered by level, the deepest
/// first (level = longest path from an output); ties by the depth-first rank.
std::vector<uint32_t> level(const View& v) {
  std::vector<uint32_t> depth(v.N, 0);
  for (uint32_t g = v.N; g-- > v.I;)  // parents before children
    for (uint32_t c : v.args(g)) depth[c] = std::max(depth[c], depth[g] + 1);
  std::vector<uint32_t> ord = dfs_inputs(v, v.g.args);
  std::stable_sort(ord.begin(), ord.end(), [&](uint32_t a, uint32_t b) { return depth[a] > depth[b]; });
  return ord;
}

/// Undirected gate/argument graph of a module (CSR, with multiplicity; neighbours sorted by id for
/// determinism) and the pieces of Sloan's algorithm that the Sloan-based orders share.
struct Csr {
  const View& v;
  std::vector<uint32_t> off, adj;
  explicit Csr(const View& vw) : v(vw), off(vw.N + 1, 0) {
    for (uint32_t g = v.I; g < v.N; ++g)
      for (uint32_t c : v.args(g)) ++off[g + 1], ++off[c + 1];
    for (uint32_t u = 0; u < v.N; ++u) off[u + 1] += off[u];
    adj.resize(off[v.N]);
    std::vector<uint32_t> fill(off.begin(), off.end() - 1);
    for (uint32_t g = v.I; g < v.N; ++g)
      for (uint32_t c : v.args(g)) adj[fill[g]++] = c, adj[fill[c]++] = g;
    for (uint32_t u = 0; u < v.N; ++u) std::sort(adj.begin() + off[u], adj.begin() + off[u + 1]);
  }
  uint32_t deg(uint32_t u) const { return off[u + 1] - off[u]; }
  uint32_t root() const { return v.g.outputs.empty() ? v.N - 1 : v.g.outputs[0]; }
  void bfs(uint32_t s, std::vector<int32_t>& dist) const {
    dist.assign(v.N, -1);
    std::vector<uint32_t> q{s};
    dist[s] = 0;
    for (size_t h = 0; h < q.size(); ++h) {
      uint32_t u = q[h];
      for (uint32_t k = off[u]; k < off[u + 1]; ++k)
        if (dist[adj[k]] < 0) dist[adj[k]] = dist[u] + 1, q.push_back(adj[k]);
    }
  }
  /// A farthest node of `dist` (maximum distance), of minimum degree, the smallest id on ties.
  uint32_t farthest(const std::vector<int32_t>& dist) const {
    int32_t ecc = *std::max_element(dist.begin(), dist.end());
    uint32_t far = UINT32_MAX;
    for (uint32_t u = 0; u < v.N; ++u)
      if (dist[u] == ecc && (far == UINT32_MAX || deg(u) < deg(far))) far = u;
    return far;
  }
  /// Pseudo-peripheral pair (George & Liu, 1979) from the module root: repeatedly jump to a farthest
  /// node of minimum degree. s = start of the Sloan numbering, e = the end used in the priority.
  void ends(uint32_t& s, uint32_t& e) const {
    std::vector<int32_t> ds, de;
    s = e = root();
    bfs(s, ds);
    for (int round = 0; round < 8; ++round) {
      int32_t ecc = 0;
      for (uint32_t u = 0; u < v.N; ++u) ecc = std::max(ecc, ds[u]);
      uint32_t far = s;
      for (uint32_t u = 0; u < v.N; ++u)
        if (ds[u] == ecc && (far == s || deg(u) < deg(far))) far = u;
      e = far;
      bfs(e, de);
      int32_t ecc_e = 0;
      for (uint32_t u = 0; u < v.N; ++u) ecc_e = std::max(ecc_e, de[u]);
      if (ecc_e <= ecc) break;
      s = e;
      ds.swap(de);
    }
  }
  /// Sloan numbering (W1 = 1, W2 = 2) from s with end e; returns the inputs in numbering order.
  std::vector<uint32_t> number(uint32_t s, uint32_t e) const {
    std::vector<int32_t> de;
    bfs(e, de);
    enum : uint8_t { Inactive, Preactive, Active, Postactive };
    std::vector<uint8_t> status(v.N, Inactive);
    std::vector<int64_t> prio(v.N);
    constexpr int64_t W1 = 1, W2 = 2;
    for (uint32_t u = 0; u < v.N; ++u) prio[u] = W1 * (de[u] < 0 ? 0 : de[u]) - W2 * (int64_t)(deg(u) + 1);
    // max-heap on (priority, -id); stale entries are skipped
    std::priority_queue<std::pair<int64_t, int64_t>> pq;
    auto push = [&](uint32_t u) { pq.push({prio[u], -(int64_t)u}); };
    std::vector<uint32_t> out;
    out.reserve(v.I);
    std::vector<uint8_t> numbered(v.N, 0);
    uint32_t count = 0;
    auto start_component = [&](uint32_t u) {
      status[u] = Preactive;
      push(u);
    };
    start_component(s);
    for (;;) {
      if (pq.empty()) {
        if (count == v.N) break;
        // a further component (not expected for a rooted module): restart at its lowest node
        uint32_t u = 0;
        while (numbered[u] || status[u] != Inactive) ++u;
        start_component(u);
        continue;
      }
      auto [p, negid] = pq.top();
      pq.pop();
      uint32_t i = (uint32_t)(-negid);
      if (numbered[i] || p != prio[i]) continue;
      if (status[i] == Preactive)
        for (uint32_t k = off[i]; k < off[i + 1]; ++k) {
          uint32_t j = adj[k];
          if (numbered[j]) continue;
          prio[j] += W2;
          if (status[j] == Inactive) status[j] = Preactive;
          push(j);
        }
      numbered[i] = 1;
      status[i] = Postactive;
      ++count;
      if (!v.gate(i)) out.push_back(i);
      for (uint32_t k = off[i]; k < off[i + 1]; ++k) {
        uint32_t j = adj[k];
        if (status[j] != Preactive) continue;
        status[j] = Active;
        prio[j] += W2;
        push(j);
        for (uint32_t kk = off[j]; kk < off[j + 1]; ++kk) {
          uint32_t m = adj[kk];
          if (numbered[m]) continue;
          prio[m] += W2;
          if (status[m] == Inactive) status[m] = Preactive;
          push(m);
        }
      }
    }
    return out;
  }
};

/// Sloan, "An algorithm for profile and wavefront reduction of sparse matrices", IJNME 23, 1986
/// (weights W1 = 1, W2 = 2 as in the original), on the undirected gate/argument graph of the module;
/// the order of the inputs is their order in the Sloan numbering. Start and end are the ends of a
/// pseudo-diameter (George & Liu, 1979) found from the module root. A small wavefront means few
/// partly-numbered gates at any time, i.e. few open sub-functions in the BDD.
std::vector<uint32_t> sloan(const View& v) {
  Csr g(v);
  uint32_t s, e;
  g.ends(s, e);
  return g.number(s, e);
}

/// Track B order study (research/order_discovery.md, rule D1): the Sloan order reversed, i.e. the
/// first-numbered input (at the pseudo-diameter end s) goes to the bottom of the BDD order.
std::vector<uint32_t> rsloan(const View& v) {
  std::vector<uint32_t> o = sloan(v);
  std::reverse(o.begin(), o.end());
  return o;
}

/// Track B order study (research/order_discovery.md, rule D4 `rsloan-span6`): reversed Sloan orders
/// from six bottom candidates b, the one with the smallest total cone span (ties: the earlier
/// candidate). Candidates: the pseudo-diameter ends s and e of sloan, then the four other inputs
/// farthest from the module root (ties: smaller degree, then smaller id). For b = s the order is
/// rsloan; for b = e the numbering starts at e with end s; otherwise it starts at b with end = the
/// node farthest from b (minimum degree, smallest id). Cost: six Sloan numberings, six span sums.
std::vector<uint32_t> rsloan_span(const View& v) {
  Csr g(v);
  uint32_t s, e;
  g.ends(s, e);
  std::vector<uint32_t> cands{s, e};
  {
    std::vector<int32_t> d;
    g.bfs(g.root(), d);
    std::vector<uint32_t> rest;
    for (uint32_t u = 0; u < v.I; ++u)
      if (u != s && u != e) rest.push_back(u);
    const size_t k = std::min<size_t>(4, rest.size());
    std::partial_sort(rest.begin(), rest.begin() + (ptrdiff_t)k, rest.end(), [&](uint32_t a, uint32_t b) {
      return d[a] != d[b] ? d[a] > d[b] : g.deg(a) != g.deg(b) ? g.deg(a) < g.deg(b) : a < b;
    });
    cands.insert(cands.end(), rest.begin(), rest.begin() + (ptrdiff_t)k);
  }
  std::vector<uint32_t> best, rank(v.I), lo(v.N), hi(v.N);
  int64_t best_span = INT64_MAX;
  std::vector<int32_t> db;
  for (uint32_t b : cands) {
    std::vector<uint32_t> o;
    if (b == s) {
      o = g.number(s, e);
    } else if (b == e) {
      o = g.number(e, s);
    } else {
      g.bfs(b, db);
      o = g.number(b, g.farthest(db));
    }
    std::reverse(o.begin(), o.end());
    for (uint32_t r = 0; r < v.I; ++r) rank[o[r]] = r;
    const int64_t span = cone_span(v, rank, lo, hi);
    if (span < best_span) {
      best_span = span;
      best = std::move(o);
    }
  }
  return best;
}

}  // namespace

int64_t total_cone_span(const ModuleGraph& g, const std::vector<uint32_t>& order) {
  View v(g);
  std::vector<uint32_t> rank(v.I), lo(v.N), hi(v.N);
  for (uint32_t r = 0; r < order.size(); ++r) rank[order[r]] = r;
  return cone_span(v, rank, lo, hi);
}

std::vector<uint32_t> compute(Order o, const ModuleGraph& g) {
  View v(g);
  if (v.I <= 1 || v.G == 0) {
    std::vector<uint32_t> id(v.I);
    for (uint32_t x = 0; x < v.I; ++x) id[x] = x;
    return id;
  }
  switch (o) {
    case Order::DfsHeavy: return dfs_weighted(v, true);
    case Order::DfsLight: return dfs_weighted(v, false);
    case Order::Dwa: return dwa(v);
    case Order::ForceSpan: return force_span(v);
    case Order::Sloan: return sloan(v);
    case Order::RSloan: return rsloan(v);
    case Order::RSloanSpan: return rsloan_span(v);
    case Order::Level: return level(v);
    default: return dfs_inputs(v, v.g.args);
  }
}

}  // namespace order
}  // namespace vibefta
