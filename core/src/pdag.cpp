#include "vibefta/pdag.hpp"

#include "pdag_order.hpp"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iterator>

namespace vibefta {

namespace {
uint64_t key_of(Pdag::Kind kind, uint32_t k, const std::vector<Lit>& sorted) {
  uint64_t h = 0x9E3779B97F4A7C15ULL ^ ((uint64_t)kind << 32) ^ k;
  for (Lit a : sorted) {
    h ^= a + 0x9E3779B97F4A7C15ULL + (h << 6) + (h >> 2);
    h *= 0xff51afd7ed558ccdULL;
  }
  return h ^ (h >> 31);
}
}  // namespace

int64_t Pdag::find_gate(uint64_t key, Kind kind, uint32_t k, const std::vector<Lit>& sorted) const {
  auto range = hashcons_.equal_range(key);
  for (auto it = range.first; it != range.second; ++it) {
    const Node& n = nodes_[it->second];
    if (n.kind != kind || n.k != k || n.args.size() != sorted.size()) continue;
    std::vector<Lit> s = n.args;
    std::sort(s.begin(), s.end());
    if (s == sorted) return it->second;
  }
  return -1;
}

Lit Pdag::var_lit(uint32_t atom) {
  if (atom >= atom_var_.size()) atom_var_.resize(atom + 1, -1);
  if (atom_var_[atom] < 0) {
    Node n{Var};
    n.atom = atom;
    nodes_.push_back(std::move(n));
    atom_var_[atom] = (int64_t)nodes_.size() - 1;
  }
  return mk_lit((uint32_t)atom_var_[atom]);
}

Lit Pdag::make_gate(Kind kind, std::vector<Lit> args, uint32_t k) {
  if (kind == Xor) {
    // XOR(a, b): pull negations out, fold constants and equal arguments
    if (args.size() != 2) throw Error("internal: xor needs two arguments");
    uint32_t parity = (args[0] & 1u) ^ (args[1] & 1u);
    Lit a = args[0] & ~1u, b = args[1] & ~1u;
    if (a == kTrue) return b ^ parity ^ 1u;  // TRUE xor b = not b
    if (b == kTrue) return a ^ parity ^ 1u;
    if (a == b) return kFalse ^ parity;
    if (a > b) std::swap(a, b);
    std::vector<Lit> s{a, b};
    uint64_t key = key_of(Xor, 0, s);
    if (int64_t f = find_gate(key, Xor, 0, s); f >= 0) return mk_lit((uint32_t)f) ^ parity;
    Node n{Xor};
    n.args = s;
    nodes_.push_back(std::move(n));
    hashcons_.emplace(key, (uint32_t)nodes_.size() - 1);
    return mk_lit((uint32_t)nodes_.size() - 1) ^ parity;
  }
  if (kind == AtLeast) {
    // multiset semantics: duplicates are kept
    std::vector<Lit> out;
    out.reserve(args.size());
    for (Lit a : args) {
      if (a == kTrue) {
        if (k > 0) --k;
      } else if (a != kFalse) {
        out.push_back(a);
      }
    }
    if (k == 0) return kTrue;
    if (k > out.size()) return kFalse;
    if (k == 1 || k == out.size()) {  // 1-of-n = OR, n-of-n = AND: continue below (no recursion)
      kind = k == 1 ? Or : And;
      args = std::move(out);
    } else {
      std::vector<Lit> sorted = out;
      std::sort(sorted.begin(), sorted.end());
      uint64_t key = key_of(AtLeast, k, sorted);
      if (int64_t f = find_gate(key, AtLeast, k, sorted); f >= 0) return mk_lit((uint32_t)f);
      Node n{AtLeast};
      n.k = k;
      n.args = std::move(out);
      nodes_.push_back(std::move(n));
      hashcons_.emplace(key, (uint32_t)nodes_.size() - 1);
      return mk_lit((uint32_t)nodes_.size() - 1);
    }
  }
  const Lit absorbing = kind == And ? kFalse : kTrue;
  const Lit neutral = kind == And ? kTrue : kFalse;
  std::vector<Lit> sorted;
  sorted.reserve(args.size());
  for (Lit a : args) {
    if (a == absorbing) return absorbing;
    if (a != neutral) sorted.push_back(a);
  }
  std::sort(sorted.begin(), sorted.end());
  sorted.erase(std::unique(sorted.begin(), sorted.end()), sorted.end());
  for (size_t i = 1; i < sorted.size(); ++i)
    if ((sorted[i] ^ 1u) == sorted[i - 1]) return absorbing;  // x and not x
  if (sorted.empty()) return neutral;
  if (sorted.size() == 1) return sorted[0];
  uint64_t key = key_of(kind, 0, sorted);
  if (int64_t f = find_gate(key, kind, 0, sorted); f >= 0) return mk_lit((uint32_t)f);
  // keep first-occurrence order (modellers' order is a useful variable-ordering hint)
  std::vector<Lit> out;
  out.reserve(sorted.size());
  std::vector<uint8_t> used(sorted.size(), 0);
  for (Lit a : args) {
    auto p = std::lower_bound(sorted.begin(), sorted.end(), a);
    if (p != sorted.end() && *p == a && !used[p - sorted.begin()]) {
      used[p - sorted.begin()] = 1;
      out.push_back(a);
    }
  }
  Node n{kind};
  n.args = std::move(out);
  nodes_.push_back(std::move(n));
  hashcons_.emplace(key, (uint32_t)nodes_.size() - 1);
  return mk_lit((uint32_t)nodes_.size() - 1);
}

void Pdag::compact(std::vector<uint32_t>* new_id) {
  const size_t n_old = nodes_.size();
  std::vector<uint32_t> newid(n_old, UINT32_MAX);
  newid[0] = 0;
  std::vector<Node> out;
  out.push_back(Node{Const});
  std::vector<std::pair<uint32_t, uint32_t>> st;
  auto visit_from = [&](Lit l) {
    if (l == kNoLit) return;
    uint32_t r = lit_node(l);
    if (r == 0 || newid[r] != UINT32_MAX) return;
    st.push_back({r, 0});
    while (!st.empty()) {
      auto& [u, i] = st.back();
      if (newid[u] != UINT32_MAX) {
        st.pop_back();
        continue;
      }
      const Node& nd = nodes_[u];
      if (i < nd.args.size()) {
        uint32_t c = lit_node(nd.args[i++]);
        if (c != 0 && newid[c] == UINT32_MAX) st.push_back({c, 0});
        continue;
      }
      Node copy = nd;
      for (Lit& a : copy.args) a = mk_lit(newid[lit_node(a)], lit_neg(a));
      newid[u] = (uint32_t)out.size();
      out.push_back(std::move(copy));
      st.pop_back();
    }
  };
  for (Lit r : roots_) visit_from(r);
  for (Lit g : gate_lit_) visit_from(g);
  auto remap_lit = [&](Lit l) -> Lit {
    if (l == kNoLit) return kNoLit;
    uint32_t id = newid[lit_node(l)];
    return id == UINT32_MAX ? kNoLit : mk_lit(id, lit_neg(l));
  };
  for (Lit& r : roots_) r = remap_lit(r);
  for (Lit& g : gate_lit_) g = remap_lit(g);
  nodes_ = std::move(out);
  if (new_id) *new_id = std::move(newid);
  hashcons_.clear();
  std::fill(atom_var_.begin(), atom_var_.end(), -1);
  for (uint32_t i = 1; i < nodes_.size(); ++i) {
    auto& n = nodes_[i];
    if (n.kind == Var) {
      atom_var_[n.atom] = i;
    } else {
      std::vector<Lit> s = n.args;
      std::sort(s.begin(), s.end());
      hashcons_.emplace(key_of(n.kind, n.k, s), i);
    }
  }
}

void Pdag::coalesce_pass(const std::vector<uint8_t>& keep_in) {
  for (int iter = 0; iter < 4; ++iter) {
    const size_t n_old = nodes_.size();
    std::vector<uint32_t> pc(n_old, 0);
    for (auto& n : nodes_)
      for (Lit a : n.args) ++pc[lit_node(a)];
    for (Lit r : roots_)
      if (r != kNoLit) pc[lit_node(r)] += 2;
    for (Lit g : gate_lit_)
      if (g != kNoLit && lit_node(g) < keep_in.size() && keep_in[lit_node(g)]) pc[lit_node(g)] += 2;
    std::vector<Lit> memo(n_old, kNoLit);
    bool changed_any = false;
    for (uint32_t i = 1; i < n_old; ++i) {  // post-order: children first
      if (nodes_[i].kind == Var) {
        memo[i] = mk_lit(i);
        continue;
      }
      const Kind kind = nodes_[i].kind;
      const uint32_t k = nodes_[i].k;
      std::vector<Lit> src = nodes_[i].args;  // copy: nodes_ may grow
      std::vector<Lit> args;
      bool changed = false;
      for (Lit a : src) {
        uint32_t c = lit_node(a);
        Lit na = c == 0 ? a : (memo[c] ^ (a & 1u));
        if (na != a) changed = true;
        uint32_t cn = lit_node(na);
        if ((kind == And || kind == Or) && cn != 0 && pc[c] == 1 &&
            (nodes_[cn].kind == And || nodes_[cn].kind == Or)) {
          bool neg = lit_neg(na);
          if (!neg && nodes_[cn].kind == kind) {  // OR into OR, AND into AND
            std::vector<Lit> sub = nodes_[cn].args;
            args.insert(args.end(), sub.begin(), sub.end());
            changed = true;
            continue;
          }
          if (neg && nodes_[cn].kind != kind) {  // De Morgan: NOT OR into AND, NOT AND into OR
            std::vector<Lit> sub = nodes_[cn].args;
            for (Lit x : sub) args.push_back(x ^ 1u);
            changed = true;
            continue;
          }
        }
        args.push_back(na);
      }
      memo[i] = changed ? make_gate(kind, std::move(args), k) : mk_lit(i);
      changed_any |= changed;
    }
    for (Lit& r : roots_) r = remap(r, memo);
    for (Lit& g : gate_lit_) g = remap(g, memo);
    // keep flags must follow nodes through compaction
    std::vector<uint8_t> keep_node;
    compact();
    if (!changed_any) break;
    (void)keep_node;
  }
}

// P9 Boolean optimization (Rauzy-style rewriting of shared variables).
// For a variable x used several times and an ancestor gate D whose value is fixed to c when x is
// fixed to v, the identity  D = (x == v) ? c : D[x := not v]  lets every other occurrence of x
// inside D be replaced by a constant:
//   v=1, c=1: D = x  or D[x:=0]      v=1, c=0: D = not x and D[x:=0]
//   v=0, c=1: D = not x or D[x:=1]   v=0, c=0: D = x  and D[x:=1]
// Rewrites are functional (hash-consed), so nodes shared with the outside are never changed.
// Returns true if the graph changed.
bool Pdag::boolean_optimization_pass() {
  bool changed_any = false;
  // parent lists (flat: parents of u are par[par_off[u] .. par_off[u + 1])), rebuilt only when the
  // graph changed (they are shared by all variables)
  std::vector<uint32_t> par_off, par;
  struct Range {
    const uint32_t *b, *e;
    const uint32_t* begin() const { return b; }
    const uint32_t* end() const { return e; }
    size_t size() const { return (size_t)(e - b); }
  };
  auto parents = [&](uint32_t u) { return Range{par.data() + par_off[u], par.data() + par_off[u + 1]}; };
  bool stale = true;
  std::vector<uint32_t> occ;
  // scratch arrays reused across variables (assign() keeps capacity: no allocation per variable)
  std::vector<uint8_t> anc, val, dest, in_cone, reach;
  size_t live_after_compact = nodes_.size();
  std::vector<uint32_t> cone_occ, dfs, anc_list;
  std::vector<Lit> sub, memo, args_buf;
  static const bool kGates = [] {
    const char* e = std::getenv("FTA_P9_GATES");
    return !e || e[0] != '0';
  }();
  static const bool kReverse = [] {
    const char* e = std::getenv("FTA_P9_REVERSE");
    return !e || e[0] != '0';  // default: closest to the root first (measured best)
  }();
  static const bool kResweep = [] {
    const char* e = std::getenv("FTA_P9_RESWEEP");
    return e && e[0] == '1';
  }();
  std::vector<uint8_t> swept;  // reverse sweep: nodes examined before the last compaction (new numbering)
  std::vector<uint32_t> new_id;
  // Sweep over the nodes: forward = deepest first; reverse = closest to the root first.
  uint32_t sweep_limit = (uint32_t)nodes_.size();
  // Work (node visits, diagnostics): parent-list rebuilds plus the ancestors of every candidate.
  size_t work = 0;
  for (uint32_t step = 1;; ++step) {
    if (!kReverse) sweep_limit = (uint32_t)nodes_.size();
    if (step >= sweep_limit) break;
    uint32_t x = kReverse ? sweep_limit - step : step;
    if (x >= nodes_.size()) continue;
    if (nodes_[x].kind != Var && !kGates) continue;  // shared gates are optimized like variables
    if (stale && nodes_.size() > 2 * live_after_compact) {
      // lazy compaction: only when garbage dominates. The sweep restarts on the new numbering; nodes
      // already examined (and unchanged since) are skipped, unless FTA_P9_RESWEEP=1.
      if (kReverse && !kResweep) {
        swept.resize(nodes_.size(), 0);
        for (uint32_t u = x + 1; u < sweep_limit; ++u) swept[u] = 1;
      }
      compact(&new_id);
      if (kReverse && !kResweep) {
        std::vector<uint8_t> moved(nodes_.size(), 0);
        for (size_t u = 0; u < new_id.size() && u < swept.size(); ++u)
          if (swept[u] && new_id[u] != UINT32_MAX) moved[new_id[u]] = 1;
        swept = std::move(moved);
      }
      live_after_compact = nodes_.size();
      step = 0;  // restart the sweep on the new numbering (stale stays true)
      sweep_limit = (uint32_t)nodes_.size();
      continue;
    }
    if (x < swept.size() && swept[x]) continue;
    const size_t n = nodes_.size();
    if (stale) {
      work += n;
      // parents among the nodes reachable from the roots and observable gates (no garbage)
      reach.assign(n, 0);
      dfs.clear();
      auto seed = [&](Lit l) {
        if (l == kNoLit || lit_node(l) == 0 || reach[lit_node(l)]) return;
        reach[lit_node(l)] = 1;
        dfs.push_back(lit_node(l));
      };
      for (Lit r : roots_) seed(r);
      for (Lit g : gate_lit_) seed(g);
      while (!dfs.empty()) {
        uint32_t u = dfs.back();
        dfs.pop_back();
        for (Lit a : nodes_[u].args) seed(a);
      }
      par_off.assign(n + 1, 0);
      for (uint32_t u = 1; u < n; ++u)
        if (reach[u])
          for (Lit a : nodes_[u].args) ++par_off[lit_node(a) + 1];
      for (size_t u = 0; u < n; ++u) par_off[u + 1] += par_off[u];
      par.resize(par_off[n]);
      {
        std::vector<uint32_t>& fill = cone_occ;  // scratch: next free slot per node
        fill.assign(par_off.begin(), par_off.end() - 1);
        for (uint32_t u = 1; u < n; ++u)
          if (reach[u])
            for (Lit a : nodes_[u].args) par[fill[lit_node(a)]++] = u;
      }
      occ.assign(n, 0);
      stale = false;
    }
    if (x >= reach.size() || !reach[x]) continue;  // garbage, or created after the parent lists
    // occurrences of x per parent
    const Range px = parents(x);
    if (px.size() < 2) continue;
    for (uint32_t pnt : px) occ[pnt] = 0;
    for (uint32_t pnt : px) ++occ[pnt];
    struct OccReset {
      std::vector<uint32_t>& o;
      Range ps;
      ~OccReset() {
        for (uint32_t q : ps)
          if (q < o.size()) o[q] = 0;
      }
    } occ_reset{occ, px};
    // Ancestors of x, in ascending (= children-first) node order. All work below is proportional to
    // the number of ancestors: the per-node arrays are read only at ancestors, after being written.
    if (anc.size() < n) {
      anc.resize(n, 0);
      cone_occ.resize(n);
      val.resize(n);
      dest.resize(n);
      in_cone.resize(n);
      sub.resize(n);
      memo.resize(n);
    }
    anc_list.clear();
    dfs.assign(1, x);
    while (!dfs.empty()) {
      uint32_t u = dfs.back();
      dfs.pop_back();
      for (uint32_t pnt : parents(u))
        if (!anc[pnt]) {
          anc[pnt] = 1;
          anc_list.push_back(pnt);
          dfs.push_back(pnt);
        }
    }
    std::sort(anc_list.begin(), anc_list.end());
    work += anc_list.size();
    struct AncReset {
      std::vector<uint8_t>& a;
      const std::vector<uint32_t>& l;
      ~AncReset() {
        for (uint32_t u : l) a[u] = 0;
      }
    } anc_reset{anc, anc_list};
    // occurrences of x in the cone of each ancestor (counting shared paths once per node)
    for (uint32_t u : anc_list) {
      uint32_t c = occ[u];
      for (Lit a : nodes_[u].args)
        if (anc[lit_node(a)]) c += cone_occ[lit_node(a)];
      cone_occ[u] = std::min<uint32_t>(c, 1u << 20);
    }
    // literal of node c after the rewrite (identity outside the ancestors)
    auto memo_of = [&](Lit l) -> Lit {
      if (l == kNoLit) return kNoLit;
      const uint32_t c = lit_node(l);
      return c != 0 && c < n && anc[c] ? memo[c] ^ (l & 1u) : l;
    };
    for (int v = 1; v >= 0; --v) {
      // constant propagation of x := v through the ancestors: 0 unknown, 1 true, 2 false
      auto lit_val = [&](Lit a) -> uint8_t {
        uint32_t c = lit_node(a);
        uint8_t r;
        if (c == 0) r = 1;
        else if (c == x) r = v ? 1 : 2;
        else if (anc[c]) r = val[c];
        else return 0;
        if (r && lit_neg(a)) r = r == 1 ? 2 : 1;
        return r;
      };
      bool any_fixed = false;
      for (uint32_t u : anc_list) {
        const Node& nd = nodes_[u];
        size_t t = 0, f = 0, k = nd.args.size();
        for (Lit a : nd.args) {
          uint8_t r = lit_val(a);
          t += r == 1;
          f += r == 2;
        }
        uint8_t r = 0;
        switch (nd.kind) {
          case And: r = f ? 2 : (t == k ? 1 : 0); break;
          case Or: r = t ? 1 : (f == k ? 2 : 0); break;
          case AtLeast: r = t >= nd.k ? 1 : (k - f < nd.k ? 2 : 0); break;
          case Xor: r = (t + f == 2) ? ((t == 1) ? 1 : 2) : 0; break;
          default: break;
        }
        val[u] = r;
        any_fixed |= r != 0;
      }
      if (!any_fixed) continue;
      // maximal fixed ancestors with at least two occurrences of x in their cone
      size_t ndest = 0;
      for (uint32_t u : anc_list) {
        dest[u] = 0;
        in_cone[u] = 0;
        if (!val[u] || cone_occ[u] < 2) continue;
        bool parent_fixed = false;
        for (uint32_t pnt : parents(u)) parent_fixed |= val[pnt] != 0 && cone_occ[pnt] >= 2;
        if (!parent_fixed) {
          dest[u] = 1;
          ++ndest;
        }
      }
      if (!ndest) continue;
      // substitution x := not v inside the cones (functional), then global rebuild
      const Lit xsub = v ? kFalse : kTrue;
      auto sub_lit = [&](Lit a) -> Lit {
        uint32_t c = lit_node(a);
        if (c == 0) return a;
        if (c == x) return xsub ^ (a & 1u);
        if (!anc[c]) return a;
        return sub[c] ^ (a & 1u);
      };
      // nodes in the cones of the destinations (only these need a substituted copy)
      size_t cone = 0;
      dfs.clear();
      for (uint32_t u : anc_list)
        if (dest[u]) {
          in_cone[u] = 1;
          dfs.push_back(u);
        }
      while (!dfs.empty()) {
        uint32_t u = dfs.back();
        dfs.pop_back();
        ++cone;
        for (Lit a : nodes_[u].args) {
          uint32_t c = lit_node(a);
          if (anc[c] && !in_cone[c]) {
            in_cone[c] = 1;
            dfs.push_back(c);
          }
        }
      }
      {
        // limit the cloning cost of one rewrite (bounded graph growth)
        static const size_t kMaxCone = [] {
          const char* e = std::getenv("FTA_P9_MAX_CONE");
          return e ? (size_t)std::atol(e) : (size_t)1 << 30;  // effectively unlimited: measured best
        }();
        if (cone > kMaxCone) continue;
      }
      bool changed = false;
      for (uint32_t u : anc_list) {
        if (in_cone[u]) {
          args_buf.clear();
          for (Lit a : nodes_[u].args) args_buf.push_back(sub_lit(a));
          sub[u] = make_gate(nodes_[u].kind, args_buf, nodes_[u].k);
        }
        Lit r;
        if (dest[u]) {
          const bool c_true = val[u] == 1;
          const Lit xl = mk_lit(x, v == 0);  // literal that is true exactly when x == v
          // D = (x == v) ? c : D[x := not v]
          r = c_true ? make_gate(Or, {xl, sub[u]}) : make_gate(And, {xl ^ 1u, sub[u]});
        } else {
          args_buf.clear();
          bool diff = false;
          for (Lit a : nodes_[u].args) {
            Lit na = memo_of(a);
            diff |= na != a;
            args_buf.push_back(na);
          }
          r = diff ? make_gate(nodes_[u].kind, args_buf, nodes_[u].k) : mk_lit(u);
        }
        memo[u] = r;
        if (r != mk_lit(u)) changed = true;
      }
      if (!changed) continue;
      for (Lit& rl : roots_) rl = memo_of(rl);
      for (Lit& g : gate_lit_) g = memo_of(g);
      changed_any = true;
      stale = true;
      ++stats.p9_rewrites;
      if (std::getenv("FTA_DEBUG") && stats.p9_rewrites % 50 == 0)
        std::fprintf(stderr, "  rewrite %zu: nodes %zu (live %zu) x=%u %s anc %zu cone %zu\n", stats.p9_rewrites, nodes_.size(),
                     live_after_compact, x, nodes_[x].kind == Var ? "var" : "gate", anc_list.size(), cone);
      break;  // graph changed: recompute structures for the next variable
    }
  }
  if (changed_any) compact();
  stats.p9_work += work;
  return changed_any;
}

void Pdag::detect_modules(std::vector<uint8_t>& is_module, Visits* visits) const {
  // Dutuit & Rauzy (1996): DFS visit times; a gate is a module iff all its descendants are
  // visited only between its entry and exit.
  const size_t n = nodes_.size();
  std::vector<uint32_t> t_enter(n, 0), t_exit(n, 0), t_last(n, 0);
  uint32_t time = 0;
  std::vector<std::pair<uint32_t, uint32_t>> st;
  // Start points: the roots, then observable gates outside their cones (after Boolean optimization an
  // observable gate may be a new node that shares nodes with a root module: its "observer" module must
  // not treat such a module as independent, so these references count as visits from outside).
  std::vector<Lit> starts = roots_;
  for (Lit g : gate_lit_)
    if (g != kNoLit) starts.push_back(g);
  for (size_t si = 0; si < starts.size(); ++si) {
    const Lit rl = starts[si];
    if (rl == kNoLit) continue;
    if (si >= roots_.size() && t_enter[lit_node(rl)] != 0) continue;  // observable inside a cone: no extra visit
    uint32_t r = lit_node(rl);
    if (r == 0) continue;
    if (t_enter[r] != 0) {
      t_last[r] = ++time;
      continue;
    }
    t_enter[r] = ++time;
    if (nodes_[r].kind == Var) {
      t_exit[r] = t_last[r] = t_enter[r];
      continue;
    }
    st.push_back({r, 0});
    while (!st.empty()) {
      auto& [u, i] = st.back();
      if (i < nodes_[u].args.size()) {
        uint32_t c = lit_node(nodes_[u].args[i++]);
        if (c == 0) continue;
        if (t_enter[c] == 0) {
          t_enter[c] = ++time;
          if (nodes_[c].kind == Var) t_exit[c] = t_last[c] = t_enter[c];
          else st.push_back({c, 0});
        } else {
          t_last[c] = ++time;
        }
        continue;
      }
      t_exit[u] = ++time;
      if (t_last[u] < t_exit[u]) t_last[u] = t_exit[u];
      st.pop_back();
    }
  }
  std::vector<uint32_t> dmin(n, UINT32_MAX), dmax(n, 0);
  is_module.assign(n, 0);
  for (uint32_t i = 1; i < n; ++i) {  // post-order
    if (nodes_[i].kind == Var || t_enter[i] == 0) continue;
    uint32_t mn = UINT32_MAX, mx = 0;
    for (Lit a : nodes_[i].args) {
      uint32_t c = lit_node(a);
      if (c == 0) continue;
      mn = std::min(mn, t_enter[c]);
      mx = std::max(mx, t_last[c]);
      if (nodes_[c].kind != Var) {
        mn = std::min(mn, dmin[c]);
        mx = std::max(mx, dmax[c]);
      }
    }
    dmin[i] = mn;
    dmax[i] = mx;
    is_module[i] = (mn > t_enter[i] && mx < t_exit[i]) ? 1 : 0;
  }
  if (visits) {
    visits->lo.assign(n, 0);
    visits->hi.assign(n, 0);
    for (uint32_t i = 1; i < n; ++i) {
      visits->lo[i] = nodes_[i].kind == Var ? t_enter[i] : std::min(t_enter[i], dmin[i]);
      visits->hi[i] = nodes_[i].kind == Var ? t_last[i] : std::max(t_last[i], dmax[i]);
    }
    visits->enter = std::move(t_enter);
    visits->exit = std::move(t_exit);
  }
}

// P6: new modules (as in SCRAM's module detection, Rakhimov). The arguments of an AND/OR gate g
// whose subgraphs are visited only inside g's DFS window, and whose visit ranges do not overlap those
// of g's other arguments, are independent of the rest of g: they are grouped into a new gate of g's
// kind (a module). First the private arguments (one parent; a variable or a module), then the other
// independent ones, which are further split into groups of overlapping visit ranges. Regrouping the
// arguments of AND/OR is associativity, so the function never changes; the new gates become separate
// BDD modules when they are large enough (module_min_vars). Returns true if the graph changed.
bool Pdag::create_modules(uint32_t min_vars) {
  std::vector<uint8_t> is_mod;
  Visits vt;
  detect_modules(is_mod, &vt);
  const size_t n = nodes_.size();
  std::vector<uint32_t> pc(n, 0);
  for (uint32_t u = 1; u < n; ++u)
    if (vt.enter[u])
      for (Lit a : nodes_[u].args) ++pc[lit_node(a)];
  std::vector<Lit> memo(n, kNoLit);
  bool changed_any = false;
  std::vector<size_t> priv_idx;
  std::vector<std::pair<uint32_t, uint32_t>> bad;  // visit ranges of the dependent arguments
  // var_prefix[t]: number of variables first entered before DFS time t (variables of a range)
  uint32_t max_time = 0;
  for (uint32_t u = 1; u < n; ++u) max_time = std::max({max_time, vt.hi[u], vt.exit[u]});
  std::vector<size_t> var_prefix(max_time + 2, 0);
  for (uint32_t u = 1; u < n; ++u)
    if (nodes_[u].kind == Var && vt.enter[u]) ++var_prefix[vt.enter[u] + 1];
  for (size_t t = 1; t < var_prefix.size(); ++t) var_prefix[t] += var_prefix[t - 1];
  for (uint32_t g = 1; g < n; ++g) {
    const Kind kind = nodes_[g].kind;
    if (kind == Var) {
      memo[g] = mk_lit(g);
      continue;
    }
    std::vector<Lit> args;
    bool diff = false;
    for (Lit a : nodes_[g].args) {
      Lit na = lit_node(a) == 0 ? a : memo[lit_node(a)] ^ (a & 1u);
      diff |= na != a;
      args.push_back(na);
    }
    const std::vector<Lit> old = nodes_[g].args;  // copy: make_gate may grow nodes_
    if ((kind == And || kind == Or) && vt.enter[g] && old.size() > 2) {
      priv_idx.clear();
      bad.clear();
      std::vector<size_t> cand;  // indices of independent, shared arguments
      for (size_t i = 0; i < old.size(); ++i) {
        const uint32_t c = lit_node(old[i]);
        const bool inside = c != 0 && vt.lo[c] > vt.enter[g] && vt.hi[c] < vt.exit[g];
        if (inside && pc[c] == 1 && (nodes_[c].kind == Var || is_mod[c])) priv_idx.push_back(i);
        else if (inside) cand.push_back(i);
        else if (c != 0) bad.push_back({vt.lo[c], vt.hi[c]});
      }
      // drop candidates whose ranges overlap a dependent argument (repeat: dropped ones are dependent)
      for (bool moved = true; moved && !cand.empty();) {
        moved = false;
        std::sort(bad.begin(), bad.end());
        std::vector<std::pair<uint32_t, uint32_t>> merged;
        for (auto r : bad) {
          if (!merged.empty() && r.first <= merged.back().second) merged.back().second = std::max(merged.back().second, r.second);
          else merged.push_back(r);
        }
        std::vector<size_t> keep;
        for (size_t i : cand) {
          const uint32_t c = lit_node(old[i]);
          auto it = std::upper_bound(merged.begin(), merged.end(), std::make_pair(vt.hi[c], UINT32_MAX));
          if (it != merged.begin() && std::prev(it)->second >= vt.lo[c]) {
            bad.push_back({vt.lo[c], vt.hi[c]});
            moved = true;
          } else {
            keep.push_back(i);
          }
        }
        cand.swap(keep);
      }
      // The remaining candidates, in groups of overlapping visit ranges. A new gate replaces a set of
      // arguments only if it has at least two of them, not all of g's, and at least min_vars variables
      // (smaller ones would be inlined again); it takes the place of its first member, so that the
      // depth-first orders see the arguments in the modeller's order.
      auto vars_in = [&](uint32_t lo, uint32_t hi) { return var_prefix[hi + 1] - var_prefix[lo]; };
      std::vector<uint8_t> moved(old.size(), 0);  // argument replaced by a new gate
      std::vector<std::pair<size_t, Lit>> made;   // (first argument index, literal) placed in g
      std::sort(cand.begin(), cand.end(), [&](size_t a, size_t b) { return vt.lo[lit_node(old[a])] < vt.lo[lit_node(old[b])]; });
      std::vector<std::pair<size_t, Lit>> items;  // (first argument index, literal) of the groups
      size_t cand_vars = 0;
      for (size_t i = 0; i < cand.size();) {
        uint32_t hi = vt.hi[lit_node(old[cand[i]])];
        const uint32_t lo = vt.lo[lit_node(old[cand[i]])];
        size_t j = i + 1;
        while (j < cand.size() && vt.lo[lit_node(old[cand[j]])] <= hi) hi = std::max(hi, vt.hi[lit_node(old[cand[j++]])]);
        std::vector<size_t> members(cand.begin() + (long)i, cand.begin() + (long)j);
        std::sort(members.begin(), members.end());
        const size_t nv = vars_in(lo, hi);
        cand_vars += nv;
        if (members.size() > 1 && members.size() < old.size() && nv >= min_vars) {
          std::vector<Lit> grp;
          for (size_t t : members) grp.push_back(args[t]);
          items.push_back({members[0], make_gate(kind, grp)});
          for (size_t t : members) moved[t] = 1;
        } else {
          for (size_t t : members) items.push_back({t, args[t]});
        }
        i = j;
      }
      std::sort(items.begin(), items.end());
      if (items.size() > 1 && cand.size() < old.size() && cand_vars >= min_vars) {
        std::vector<Lit> lits;
        for (auto& it : items) lits.push_back(it.second);
        made.push_back({items[0].first, make_gate(kind, lits)});
        for (size_t t : cand) moved[t] = 1;
      } else {
        for (auto& it : items)  // groups stay at g's level, at the place of their first member
          if (moved[it.first]) made.push_back(it);
      }
      size_t priv_vars = 0;
      for (size_t t : priv_idx) priv_vars += vars_in(vt.lo[lit_node(old[t])], vt.hi[lit_node(old[t])]);
      if (priv_idx.size() > 1 && priv_idx.size() < old.size() && priv_vars >= min_vars) {
        std::vector<Lit> lits;
        for (size_t t : priv_idx) lits.push_back(args[t]);
        made.push_back({priv_idx[0], make_gate(kind, lits)});
        for (size_t t : priv_idx) moved[t] = 1;
      }
      std::sort(made.begin(), made.end());
      std::vector<Lit> out;
      size_t m = 0;
      for (size_t i = 0; i < old.size(); ++i) {
        for (; m < made.size() && made[m].first == i; ++m) out.push_back(made[m].second);
        if (!moved[i]) out.push_back(args[i]);
      }
      if (out.size() < old.size()) {
        args = std::move(out);
        diff = true;
      }
    }
    memo[g] = diff ? make_gate(kind, std::move(args), nodes_[g].k) : mk_lit(g);
    changed_any |= memo[g] != mk_lit(g);
  }
  if (!changed_any) return false;
  for (Lit& r : roots_) r = remap(r, memo);
  for (Lit& gl : gate_lit_) gl = remap(gl, memo);
  compact();
  return true;
}

// P7: merge common arguments (idea from SCRAM, Rakhimov: preprocessor.cc MergeCommonArgs; own
// algorithm). Gates of kind `op` (AND or OR) that share at least two arguments get these arguments
// replaced by one new shared gate of the same kind: OR(a,b,c), OR(a,b,d) -> OR(G,c), OR(G,d) with
// G = OR(a,b). Associativity only, so the function never changes. Options are the pairwise
// intersections of the gates' shared arguments; each option is applied (smallest first) to every
// gate that still contains all its arguments. Nested options are found in the next
// round (the caller repeats the pass). A gate whose arguments are all in another gate is reused by
// hash-consing (SCRAM's "perfect substitution"). Work is capped (deterministic: counted visits).
bool Pdag::merge_common_args_pass(Kind op) {
  const size_t n = nodes_.size();
  std::vector<uint32_t> cnt(2 * n, 0);  // per literal: number of op gates with this argument
  size_t edges = 0;
  for (uint32_t u = 1; u < n; ++u) {
    edges += nodes_[u].args.size();
    if (nodes_[u].kind == op)
      for (Lit a : nodes_[u].args) ++cnt[a];
  }
  // candidates: op gates with at least two shared arguments (sorted literal lists)
  std::vector<std::vector<Lit>> common(n);
  std::vector<std::vector<uint32_t>> occ(2 * n);  // literal -> candidate gates (ascending)
  std::vector<uint32_t> cands;
  for (uint32_t u = 1; u < n; ++u) {
    if (nodes_[u].kind != op) continue;
    std::vector<Lit> c;
    for (Lit a : nodes_[u].args)
      if (cnt[a] > 1) c.push_back(a);
    if (c.size() < 2) continue;
    std::sort(c.begin(), c.end());
    for (Lit a : c) occ[a].push_back(u);
    common[u] = std::move(c);
    cands.push_back(u);
  }
  if (cands.size() < 2) return false;
  // options: exact pairwise intersections of at least two arguments
  const size_t cap = 20 * (n + edges) + (1u << 20);
  size_t work = 0;
  std::vector<std::vector<Lit>> options;
  std::vector<uint32_t> shared(n, 0), touched;
  for (uint32_t g : cands) {
    if (work > cap) break;
    touched.clear();
    for (Lit a : common[g])
      for (uint32_t h : occ[a]) {
        ++work;
        if (h <= g) continue;
        if (!shared[h]++) touched.push_back(h);
      }
    std::sort(touched.begin(), touched.end());
    for (uint32_t h : touched) {
      if (shared[h] >= 2) {
        std::vector<Lit> is;
        std::set_intersection(common[g].begin(), common[g].end(), common[h].begin(), common[h].end(), std::back_inserter(is));
        work += common[g].size() + common[h].size();
        options.push_back(std::move(is));
      }
      shared[h] = 0;
    }
  }
  std::sort(options.begin(), options.end(), [](const std::vector<Lit>& a, const std::vector<Lit>& b) {
    return a.size() != b.size() ? a.size() < b.size() : a < b;
  });
  options.erase(std::unique(options.begin(), options.end()), options.end());
  // greedy application; cur: current (sorted) shared arguments of each candidate
  std::vector<std::vector<uint32_t>> applied(n);  // per gate: indices of the merges it receives
  std::vector<std::vector<Lit>> merges;           // arguments of each new gate (old literals)
  std::vector<uint32_t> members;
  for (const auto& is : options) {
    if (work > 2 * cap) break;
    // gates that still contain all of `is`: scan the shortest occurrence list
    const std::vector<uint32_t>* best = &occ[is[0]];
    for (Lit a : is)
      if (occ[a].size() < best->size()) best = &occ[a];
    members.clear();
    for (uint32_t g : *best) {
      work += is.size();
      if (std::includes(common[g].begin(), common[g].end(), is.begin(), is.end())) members.push_back(g);
    }
    if (members.size() < 2) continue;
    const uint32_t j = (uint32_t)merges.size();
    merges.push_back(is);
    for (uint32_t g : members) {
      applied[g].push_back(j);
      std::vector<Lit> rest;
      std::set_difference(common[g].begin(), common[g].end(), is.begin(), is.end(), std::back_inserter(rest));
      common[g] = std::move(rest);  // the new gate is not a candidate in this round
    }
  }
  if (merges.empty()) return false;
  // rebuild (post-order). A merged gate takes the place of its first argument in each gate, so that the
  // depth-first orders see the arguments in the modeller's order; its own arguments follow the order of
  // the first gate that receives it.
  std::vector<Lit> memo(n, kNoLit);
  std::vector<Lit> made(merges.size(), kNoLit);
  std::vector<int32_t> slot(2 * n, -1);  // literal -> merge index within the current gate
  bool changed_any = false;
  for (uint32_t g = 1; g < n; ++g) {
    if (nodes_[g].kind == Var) {
      memo[g] = mk_lit(g);
      continue;
    }
    const std::vector<Lit> old = nodes_[g].args;  // copy: make_gate may grow nodes_
    for (uint32_t j : applied[g])
      for (Lit a : merges[j]) slot[a] = (int32_t)j;
    std::vector<Lit> args;
    bool diff = !applied[g].empty();
    for (Lit a : old) {
      const Lit na = remap(a, memo);
      diff |= na != a;
      const int32_t s = slot[a];
      if (s == -1) {
        args.push_back(na);
        continue;
      }
      if (s < -1) continue;  // member of a merged gate that is already placed
      const auto j = (uint32_t)s;
      if (made[j] == kNoLit) {
        std::vector<Lit> sub;
        for (Lit b : old)
          if (slot[b] == s) sub.push_back(remap(b, memo));
        made[j] = make_gate(op, sub);
        ++stats.p7_merges;
      }
      args.push_back(made[j]);
      for (Lit b : merges[j]) slot[b] = -2;
    }
    for (Lit a : old) slot[a] = -1;
    memo[g] = diff ? make_gate(nodes_[g].kind, std::move(args), nodes_[g].k) : mk_lit(g);
    changed_any |= memo[g] != mk_lit(g);
  }
  for (Lit& r : roots_) r = remap(r, memo);
  for (Lit& gl : gate_lit_) gl = remap(gl, memo);
  compact();
  return changed_any;
}

// P8: distributivity (idea from SCRAM, Rakhimov: preprocessor.cc DetectDistributivity; own algorithm).
// For a gate g of kind K (AND or OR) and its positive arguments of the dual kind D:
//   absorption: an argument of g inside a D argument makes that argument redundant
//     (AND(a, OR(a,b)) = a; OR(a, AND(a,b)) = a), and a D argument whose arguments include those of
//     another D argument is redundant (AND(OR(a,b), OR(a,b,c)) = OR(a,b));
//   factoring: D arguments sharing literals I are replaced by D(I, K(D(rest_1), D(rest_2), ...)),
//     e.g. AND(OR(a,b), OR(a,c)) -> OR(a, AND(b,c)); greedy, largest saving first.
// Functional rewrite: shared D gates stay as they are for their other parents. Returns true if changed.
bool Pdag::distributivity_pass() {
  const size_t n = nodes_.size();
  std::vector<Lit> memo(n, kNoLit);
  bool changed_any = false;
  constexpr size_t kMaxCand = 64;  // factoring is quadratic in the candidates of one gate
  for (uint32_t g = 1; g < n; ++g) {
    if (nodes_[g].kind == Var) {
      memo[g] = mk_lit(g);
      continue;
    }
    const Kind kind = nodes_[g].kind;
    std::vector<Lit> args;
    bool diff = false;
    for (Lit a : nodes_[g].args) {
      const Lit na = remap(a, memo);
      diff |= na != a;
      args.push_back(na);
    }
    if ((kind == And || kind == Or) && args.size() >= 2) {
      const Kind dual = kind == And ? Or : And;
      std::vector<size_t> cand;
      for (size_t i = 0; i < args.size(); ++i)
        if (!lit_neg(args[i]) && lit_node(args[i]) != 0 && nodes_[lit_node(args[i])].kind == dual) cand.push_back(i);
      if (!cand.empty()) {
        std::vector<Lit> own = args;
        std::sort(own.begin(), own.end());
        std::vector<std::vector<Lit>> A(args.size());
        std::vector<uint8_t> drop(args.size(), 0);
        std::vector<Lit> repl(args.size(), kNoLit);
        for (size_t i : cand) {
          A[i] = nodes_[lit_node(args[i])].args;
          std::sort(A[i].begin(), A[i].end());
          for (Lit b : A[i])
            if (std::binary_search(own.begin(), own.end(), b)) {
              drop[i] = 1;
              break;
            }
        }
        std::stable_sort(cand.begin(), cand.end(), [&](size_t a, size_t b) { return A[a].size() < A[b].size(); });
        std::vector<size_t> kept;
        for (size_t i : cand) {
          if (drop[i]) continue;
          if (kept.size() <= kMaxCand)
            for (size_t k : kept)
              if (std::includes(A[i].begin(), A[i].end(), A[k].begin(), A[k].end())) {
                drop[i] = 1;
                break;
              }
          if (!drop[i]) kept.push_back(i);
        }
        if (kept.size() >= 2 && kept.size() <= kMaxCand) {
          std::sort(kept.begin(), kept.end());
          std::vector<std::vector<Lit>> options;
          for (size_t x = 0; x < kept.size(); ++x)
            for (size_t y = x + 1; y < kept.size(); ++y) {
              std::vector<Lit> is;
              std::set_intersection(A[kept[x]].begin(), A[kept[x]].end(), A[kept[y]].begin(), A[kept[y]].end(),
                                    std::back_inserter(is));
              if (!is.empty()) options.push_back(std::move(is));
            }
          std::sort(options.begin(), options.end());
          options.erase(std::unique(options.begin(), options.end()), options.end());
          std::vector<uint8_t> used(args.size(), 0);
          std::vector<size_t> members, best_members;
          for (;;) {
            size_t best_score = 0;
            const std::vector<Lit>* best = nullptr;
            for (const auto& is : options) {
              members.clear();
              for (size_t i : kept)
                if (!used[i] && std::includes(A[i].begin(), A[i].end(), is.begin(), is.end())) members.push_back(i);
              const size_t score = members.size() < 2 ? 0 : (members.size() - 1) * is.size();
              if (score > best_score) {
                best_score = score;
                best = &is;
                best_members = members;
              }
            }
            if (!best) break;
            std::vector<Lit> inner;
            for (size_t i : best_members) {
              std::vector<Lit> rest;
              for (Lit b : nodes_[lit_node(args[i])].args)  // modeller's order
                if (!std::binary_search(best->begin(), best->end(), b)) rest.push_back(b);
              inner.push_back(make_gate(dual, rest));
              used[i] = 1;
              drop[i] = 1;
            }
            std::vector<Lit> outer;
            for (Lit b : nodes_[lit_node(args[best_members[0]])].args)
              if (std::binary_search(best->begin(), best->end(), b)) outer.push_back(b);
            outer.push_back(make_gate(kind, inner));
            repl[best_members[0]] = make_gate(dual, outer);
          }
        }
        std::vector<Lit> out;
        for (size_t i = 0; i < args.size(); ++i) {
          if (repl[i] != kNoLit) out.push_back(repl[i]);
          else if (!drop[i]) out.push_back(args[i]);
        }
        if (out.size() != args.size() || out != args) {
          args.swap(out);
          diff = true;
          ++stats.p8_rewrites;
        }
      }
    }
    memo[g] = diff ? make_gate(kind, std::move(args), nodes_[g].k) : mk_lit(g);
    changed_any |= memo[g] != mk_lit(g);
  }
  if (!changed_any) return false;
  for (Lit& r : roots_) r = remap(r, memo);
  for (Lit& gl : gate_lit_) gl = remap(gl, memo);
  compact();
  return true;
}

std::vector<PdagOptions::Order> Pdag::wanted_orders(const PdagOptions& opt) {
  // Orders of the portfolio, the requested one first (only `order` when not racing).
  std::vector<PdagOptions::Order> wanted{opt.order};
  if (opt.auto_order)
    for (PdagOptions::Order o : opt.portfolio)
      if (std::find(wanted.begin(), wanted.end(), o) == wanted.end()) wanted.push_back(o);
  return wanted;
}

void Pdag::global_positions(const std::vector<PdagOptions::Order>& wanted, std::vector<std::vector<uint32_t>>& all_pos,
                            std::vector<std::vector<uint32_t>>& all_end) {
  const size_t n = nodes_.size();
  // parent counts (shared-first ordering heuristic)
  std::vector<uint32_t> pc(n, 0);
  for (auto& nd : nodes_)
    for (Lit a : nd.args) ++pc[lit_node(a)];

  // Global DFS (one per ordering heuristic): variable positions and module windows.
  auto dfs_positions = [&](PdagOptions::Order order, std::vector<uint32_t>& pos, std::vector<uint32_t>& pos_end) {
    pos.assign(n, UINT32_MAX);
    pos_end.assign(n, 0);
    uint32_t next_pos = 0;
    struct Frame {
      uint32_t u;
      std::vector<Lit> ch;
      size_t i;
    };
    std::vector<Frame> st;
    std::vector<uint8_t> seen(n, 0);
    auto children = [&](uint32_t u) {
      std::vector<Lit> c = nodes_[u].args;
      if (order == PdagOptions::Order::DfsSharedFirst)
        std::stable_sort(c.begin(), c.end(), [&](Lit a, Lit b) { return pc[lit_node(a)] > pc[lit_node(b)]; });
      if (order == PdagOptions::Order::Topo)  // SCRAM (pdag::TopologicalOrder): gates, then variables
        std::stable_sort(c.begin(), c.end(), [&](Lit a, Lit b) {
          const bool ga = nodes_[lit_node(a)].kind != Var, gb = nodes_[lit_node(b)].kind != Var;
          return ga != gb ? ga : pc[lit_node(a)] > pc[lit_node(b)];
        });
      return c;
    };
    auto enter = [&](uint32_t u) {
      seen[u] = 1;
      pos[u] = next_pos;
      if (nodes_[u].kind == Var) pos_end[u] = ++next_pos;
      else st.push_back({u, children(u), 0});
    };
    for (Lit rl : roots_) {
      if (rl == kNoLit || lit_node(rl) == 0 || seen[lit_node(rl)]) continue;
      enter(lit_node(rl));
      while (!st.empty()) {
        Frame& f = st.back();
        if (f.i < f.ch.size()) {
          uint32_t c = lit_node(f.ch[f.i++]);
          if (c != 0 && !seen[c]) enter(c);
          continue;
        }
        pos_end[f.u] = next_pos;
        st.pop_back();
      }
    }
    // nodes reachable only from observable gates (extra roots) get positions after the rest
    for (uint32_t u = 1; u < n; ++u)
      if (pos[u] == UINT32_MAX && nodes_[u].kind == Var) pos[u] = pos_end[u] = next_pos++;
  };
  using Order = PdagOptions::Order;
  // MinSpan compares all ten orders, so it needs every global one
  auto wants = [&](Order o) {
    return std::find(wanted.begin(), wanted.end(), o) != wanted.end() ||
           std::find(wanted.begin(), wanted.end(), Order::MinSpan) != wanted.end();
  };
  // Global orders: positions of every node (index 0 dfs, 1 dfs-shared-first, 2 force, 3 topo). The
  // DFS one is always computed: it defines the module windows.
  // Orders whose positions the snapshot of the graph before P7/P8/P6 (atom_rank_, below) overwrites
  // are not computed on this graph (only their size and the unset entry of node 0 remain).
  auto overwritten = [&](size_t k) { return k < atom_rank_.size() && !atom_rank_[k].empty(); };
  const auto t_orders = std::chrono::steady_clock::now();
  all_pos.assign(4, {});
  all_end.assign(4, {});
  dfs_positions(Order::Dfs, all_pos[0], all_end[0]);
  for (Order o : {Order::DfsSharedFirst, Order::Topo}) {
    const size_t k = o == Order::Topo ? 3 : 1;
    if (!wants(o)) continue;
    if (overwritten(k)) all_pos[k].assign(n, UINT32_MAX);
    else dfs_positions(o, all_pos[k], all_end[k]);
  }
  if (wants(Order::Force) && overwritten(2)) {
    all_pos[2].assign(n, UINT32_MAX);
    all_end[2] = all_end[0];
  } else if (wants(Order::Force)) {
    // FORCE (Aloul, Markov & Sakallah 2003) on the bipartite gate/argument graph, starting from the
    // DFS order: a gate sits at the centre of gravity of its arguments, a variable at the centre of
    // gravity of its parents; variables are re-ranked each iteration. Deterministic.
    std::vector<double> x(n, 0.0);
    std::vector<uint32_t> vars;
    for (uint32_t u = 1; u < n; ++u)
      if (nodes_[u].kind == Var && all_pos[0][u] != UINT32_MAX) vars.push_back(u);
    std::sort(vars.begin(), vars.end(), [&](uint32_t a, uint32_t b) { return all_pos[0][a] < all_pos[0][b]; });
    for (size_t r = 0; r < vars.size(); ++r) x[vars[r]] = (double)r;
    std::vector<double> sum(n), cnt(n);
    for (int it = 0; it < 20; ++it) {
      for (uint32_t u = 1; u < n; ++u) {  // post-order: gates after their arguments
        if (nodes_[u].kind == Var) continue;
        double s0 = 0;
        for (Lit a : nodes_[u].args) s0 += x[lit_node(a)];
        x[u] = nodes_[u].args.empty() ? 0 : s0 / nodes_[u].args.size();
      }
      std::fill(sum.begin(), sum.end(), 0.0);
      std::fill(cnt.begin(), cnt.end(), 0.0);
      for (uint32_t u = 1; u < n; ++u) {
        if (nodes_[u].kind == Var) continue;
        for (Lit a : nodes_[u].args) {
          sum[lit_node(a)] += x[u];
          cnt[lit_node(a)] += 1;
        }
      }
      for (uint32_t v : vars)
        if (cnt[v] > 0) x[v] = sum[v] / cnt[v];
      std::stable_sort(vars.begin(), vars.end(), [&](uint32_t a, uint32_t b) { return x[a] < x[b]; });
      for (size_t r = 0; r < vars.size(); ++r) x[vars[r]] = (double)r;
    }
    all_pos[2].assign(n, UINT32_MAX);
    all_end[2] = all_end[0];
    for (size_t r = 0; r < vars.size(); ++r) all_pos[2][vars[r]] = (uint32_t)r;
    // sub-module roots: position of their first (smallest) variable, so blocks stay together
    for (uint32_t u = 1; u < n; ++u) {
      if (nodes_[u].kind == Var) continue;
      uint32_t mn = UINT32_MAX;
      for (Lit a : nodes_[u].args) mn = std::min(mn, all_pos[2][lit_node(a)]);
      all_pos[2][u] = mn;
    }
  }
  stats.order_ms += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_orders).count();
  // After new modules (P6) the orders are those of the graph before P6 (atom_rank_): P6 only groups
  // independent arguments, which then form one input of their parent; a sub-module root takes the
  // position of its first variable.
  if (!atom_rank_.empty())
    for (size_t k = 0; k < 4; ++k) {
      if (all_pos[k].empty() || atom_rank_[k].empty()) continue;
      for (uint32_t u = 1; u < n; ++u) {  // post-order
        if (nodes_[u].kind == Var) {
          all_pos[k][u] = atom_rank_[k][nodes_[u].atom];
          continue;
        }
        uint32_t mn = UINT32_MAX;
        for (Lit a : nodes_[u].args) mn = std::min(mn, all_pos[k][lit_node(a)]);
        all_pos[k][u] = mn;
      }
    }
}

void Pdag::build_modules(const PdagOptions& opt, const std::vector<uint8_t>& observable) {
  modules_.clear();
  module_index_.clear();
  const size_t n = nodes_.size();
  std::vector<uint8_t> is_mod;
  if (opt.modules) detect_modules(is_mod);
  else is_mod.assign(n, 0);

  // Global orders: positions of every node (index 0 dfs, 1 dfs-shared-first, 2 force, 3 topo).
  using Order = PdagOptions::Order;
  const std::vector<Order> wanted = wanted_orders(opt);
  std::vector<std::vector<uint32_t>> all_pos, all_end;
  global_positions(wanted, all_pos, all_end);
  // module windows (sizes) from a plain DFS of the current graph: all_pos[0] itself unless the
  // snapshot before P7/P8/P6 (atom_rank_) replaced it
  std::vector<std::vector<uint32_t>> win_pos, win_end;
  if (!atom_rank_.empty()) {
    std::vector<std::vector<uint32_t>> saved;
    saved.swap(atom_rank_);
    global_positions({Order::Dfs}, win_pos, win_end);
    saved.swap(atom_rank_);
  }
  const std::vector<uint32_t>& pos = win_pos.empty() ? all_pos[0] : win_pos[0];
  const std::vector<uint32_t>& pos_end = win_end.empty() ? all_end[0] : win_end[0];
  // Research hook FTA_DUMP_STUDY (core/src/circuit.cpp): every static order of every module, from
  // a separate computation of all global orders (positions of the wanted ones are identical).
  const bool study = std::getenv("FTA_DUMP_STUDY") != nullptr;
  std::vector<std::vector<uint32_t>> study_pos, study_end;
  if (study) global_positions(PdagOptions::all_orders(), study_pos, study_end);

  // Separate modules: every root, plus module gates with enough variables.
  std::vector<uint8_t> sep(n, 0);
  for (uint32_t i = 1; i < n; ++i)
    if (is_mod[i] && nodes_[i].kind != Var && pos[i] != UINT32_MAX && pos_end[i] - pos[i] >= opt.module_min_vars)
      sep[i] = 1;
  for (Lit rl : roots_)
    if (rl != kNoLit && lit_node(rl) != 0) sep[lit_node(rl)] = 1;

  // Phase 1: internal structure of each reachable separate module (iterative).
  std::unordered_map<uint32_t, Module> recs;
  std::vector<uint32_t> todo;
  for (Lit rl : roots_)
    if (rl != kNoLit && lit_node(rl) != 0) todo.push_back(lit_node(rl));
  std::vector<uint8_t> claimed_output(n, 0);
  std::vector<uint32_t> extra_roots;  // observable gates outside every module: own "observer" modules
  for (;;) {
    if (todo.empty()) {
      for (uint32_t u = 1; u < n; ++u)
        if (observable[u] && nodes_[u].kind != Var && !claimed_output[u] && !recs.count(u)) {
          // NOT marked separate: other modules must keep expanding it (it may share variables)
          extra_roots.push_back(u);
          todo.push_back(u);
          claimed_output[u] = 1;
        }
      if (todo.empty()) break;
    }
    uint32_t root = todo.back();
    todo.pop_back();
    if (recs.count(root)) continue;
    Module m;
    m.node = root;
    m.outputs.push_back(root);
    if (nodes_[root].kind == Var) {
      m.inputs.push_back(root);
    } else {
      std::unordered_map<uint32_t, uint8_t> seen;
      std::vector<std::pair<uint32_t, size_t>> st{{root, 0}};
      seen[root] = 1;
      while (!st.empty()) {
        auto& [u, i] = st.back();
        if (i < nodes_[u].args.size()) {
          uint32_t c = lit_node(nodes_[u].args[i++]);
          if (c == 0 || seen.count(c)) continue;
          seen[c] = 1;
          if (nodes_[c].kind == Var) {
            m.inputs.push_back(c);
          } else if (sep[c]) {
            m.inputs.push_back(c);
            m.submodules.push_back(c);  // node id for now; converted to module index below
            todo.push_back(c);
          } else {
            st.push_back({c, 0});
          }
          continue;
        }
        if (u != root && observable[u] && !claimed_output[u]) {
          claimed_output[u] = 1;
          m.outputs.push_back(u);
        }
        m.gates.push_back(u);
        st.pop_back();
      }
    }
    m.dfs_inputs = m.inputs;  // discovery order of the DFS above
    const auto t_mod_orders = std::chrono::steady_clock::now();
    // Read-once AND/OR module (only AND/OR gates, no input or gate with two parent occurrences in the
    // module): the canonical depth-first order keeps every sub-formula's inputs together, so its BDD
    // has the minimum n + 1 nodes. The global dfs positions come from the graph before P7/P8/P6
    // (snapshot above) and can split a regrouped sub-formula; such a module uses its canonical order
    // as its dfs order (Phase B6, docs/PROGRESS.md).
    bool read_once = nodes_[root].kind != Var;
    if (read_once) {
      std::unordered_map<uint32_t, uint8_t> occ;
      for (uint32_t gte : m.gates) {
        if (nodes_[gte].kind != And && nodes_[gte].kind != Or) {
          read_once = false;
          break;
        }
        for (Lit a : nodes_[gte].args)
          if (lit_node(a) != 0 && ++occ[lit_node(a)] > 1) {
            read_once = false;
            break;
          }
        if (!read_once) break;
      }
    }
    // global order kk (0 dfs, 1 dfs-shared-first, 2 force, 3 topo) restricted to the module
    auto restrict_global = [&](size_t kk, const std::vector<std::vector<uint32_t>>& gpos) {
      std::vector<uint32_t> in = m.dfs_inputs;
      if (kk == 0 && read_once) return in;
      std::stable_sort(in.begin(), in.end(), [&](uint32_t a, uint32_t b) { return gpos[kk][a] < gpos[kk][b]; });
      return in;
    };
    if (std::find(wanted.begin(), wanted.end(), Order::MinSpan) != wanted.end())
      for (size_t kk = 0; kk < 4; ++kk) m.global_orders.push_back(restrict_global(kk, all_pos));  // MinSpan's candidates
    for (Order o : wanted) {
      m.order_kinds.push_back(o);
      if (order::is_local(o)) {  // computed on first use (input_order), except the primary
        m.input_orders.push_back(m.input_orders.empty() ? local_order(m, o) : std::vector<uint32_t>{});
        continue;
      }
      int kk = o == Order::DfsSharedFirst ? 1 : o == Order::Force ? 2 : o == Order::Topo ? 3 : 0;
      m.input_orders.push_back(restrict_global(kk, all_pos));
    }
    if (study)
      for (Order o : PdagOptions::all_orders()) {
        if (o == Order::MinSpan) continue;  // derived from the ten others
        if (order::is_local(o)) {
          m.study_orders.push_back(local_order(m, o));
          continue;
        }
        int kk = o == Order::DfsSharedFirst ? 1 : o == Order::Force ? 2 : o == Order::Topo ? 3 : 0;
        m.study_orders.push_back(restrict_global(kk, study_pos));
      }
    m.inputs = m.input_orders[0];
    stats.order_ms += std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t_mod_orders).count();
    recs.emplace(root, std::move(m));
  }
  // Phase 2: post-order over the module DAG (children first), iterative.
  std::vector<std::pair<uint32_t, size_t>> st;
  std::unordered_map<uint32_t, uint8_t> done;
  std::vector<uint32_t> all_roots;
  for (Lit rl : roots_)
    if (rl != kNoLit && lit_node(rl) != 0) all_roots.push_back(lit_node(rl));
  all_roots.insert(all_roots.end(), extra_roots.begin(), extra_roots.end());
  for (uint32_t root : all_roots) {
    if (done.count(root)) continue;
    st.push_back({root, 0});
    done[root] = 1;
    while (!st.empty()) {
      auto& [u, i] = st.back();
      const Module& rec = recs.at(u);
      if (i < rec.submodules.size()) {
        uint32_t c = rec.submodules[i++];
        if (!done.count(c)) {
          done[c] = 1;
          st.push_back({c, 0});
        }
        continue;
      }
      module_index_[u] = (uint32_t)modules_.size();
      modules_.push_back(std::move(recs.at(u)));  // visited once (done)
      st.pop_back();
    }
  }
  for (auto& m : modules_)
    for (auto& s : m.submodules) s = module_index_.at(s);
  stats.modules = modules_.size();
  for (auto& m : modules_) stats.max_module_inputs = std::max(stats.max_module_inputs, m.inputs.size());
}

std::vector<uint32_t> Pdag::local_order(const Module& m, PdagOptions::Order o) const {
  // Module graph with local ids: inputs in canonical DFS order, then the gates (children first).
  order::ModuleGraph mg;
  const std::vector<uint32_t>& canon = m.dfs_inputs;
  std::unordered_map<uint32_t, uint32_t> local_id;  // lookups only (no iteration)
  local_id.reserve(canon.size() + m.gates.size());
  mg.n_inputs = (uint32_t)canon.size();
  for (uint32_t k = 0; k < canon.size(); ++k) local_id[canon[k]] = k;
  for (uint32_t k = 0; k < m.gates.size(); ++k) local_id[m.gates[k]] = mg.n_inputs + k;
  mg.args.resize(m.gates.size());
  for (uint32_t k = 0; k < m.gates.size(); ++k)
    for (Lit a : nodes_[m.gates[k]].args)
      if (lit_node(a) != 0) mg.args[k].push_back(local_id.at(lit_node(a)));
  for (uint32_t u : m.outputs) mg.outputs.push_back(local_id.at(u));
  std::vector<uint32_t> perm, in;
  if (o == PdagOptions::Order::MinSpan) {
    // the ten orders (global ones restricted to the module, local ones computed here); the one with
    // the smallest total cone span, ties: the first in all_orders()
    if (m.global_orders.size() != 4) throw Error("internal: min-span order without the global orders");
    auto global = [&](size_t kk) {
      std::vector<uint32_t> c;
      c.reserve(m.global_orders[kk].size());
      for (uint32_t u : m.global_orders[kk]) c.push_back(local_id.at(u));
      return c;
    };
    std::vector<std::vector<uint32_t>> cands{global(0), global(1), global(2)};
    for (PdagOptions::Order lo : {PdagOptions::Order::DfsHeavy, PdagOptions::Order::DfsLight, PdagOptions::Order::Dwa,
                                  PdagOptions::Order::ForceSpan, PdagOptions::Order::Sloan, PdagOptions::Order::Level})
      cands.push_back(order::compute(lo, mg));
    cands.push_back(global(3));
    int64_t best = INT64_MAX;
    for (auto& c : cands) {
      const int64_t s = order::total_cone_span(mg, c);
      if (s < best) {
        best = s;
        perm = std::move(c);
      }
    }
  } else {
    perm = order::compute(o, mg);
  }
  in.reserve(perm.size());
  for (uint32_t x : perm) in.push_back(canon[x]);
  return in;
}

const std::vector<uint32_t>& Pdag::input_order(size_t mi, size_t k) const {
  const Module& m = modules_[mi];
  if (m.input_orders[k].empty() && !m.inputs.empty()) m.input_orders[k] = local_order(m, m.order_kinds[k]);
  return m.input_orders[k];
}

Pdag Pdag::build(const Model& model, const Instance& in, const std::vector<std::string>& roots, const PdagOptions& opt) {
  Pdag p;
  p.nodes_.push_back(Node{Const});
  p.atom_var_.assign(in.atoms().size(), -1);
  p.gate_lit_.assign(model.gates.size(), kNoLit);
  const auto& eva = in.event_atoms();

  auto event_lit = [&](const std::string& id) -> Lit {
    const ElemRef* r = model.find(id);
    if (!r) throw Error("undefined event '" + id + "'");
    switch (r->kind) {
      case ElemKind::Gate: return p.gate_lit_[r->index];
      case ElemKind::House: return model.house_events[r->index].state ? kTrue : kFalse;
      case ElemKind::Basic: {
        const auto& atoms = eva.at(r->index);
        if (atoms.empty()) throw Error("basic event '" + id + "' has no atoms");
        if (atoms.size() == 1) return p.var_lit(atoms[0]);
        std::vector<Lit> a;
        for (uint32_t at : atoms) a.push_back(p.var_lit(at));
        return p.make_gate(Or, a);
      }
      default: throw Error("'" + id + "' is not an event");
    }
  };
  auto compute_gate = [&](uint32_t gi) {
    const Gate& g = model.gates[gi];
    if (is_dynamic(g.op))
      throw Error("gate '" + g.id + "' is a dynamic gate (" + to_string(g.op) + "); dynamic fault trees are not supported yet");
    std::vector<Lit> a;
    a.reserve(g.inputs.size());
    for (auto& x : g.inputs) a.push_back(event_lit(x));
    Lit r = kNoLit;
    switch (g.op) {
      case GateOp::And: r = p.make_gate(And, a); break;
      case GateOp::Or: r = p.make_gate(Or, a); break;
      case GateOp::AtLeast: r = p.make_gate(AtLeast, a, (uint32_t)std::max(0, g.k)); break;
      case GateOp::Not: r = a.at(0) ^ 1u; break;
      case GateOp::Null: r = a.at(0); break;
      case GateOp::Nand: r = p.make_gate(And, a) ^ 1u; break;
      case GateOp::Nor: r = p.make_gate(Or, a) ^ 1u; break;
      case GateOp::Xor: r = p.make_gate(Xor, {a.at(0), a.at(1)}); break;
      case GateOp::Iff: r = p.make_gate(Xor, {a.at(0), a.at(1)}) ^ 1u; break;
      default: throw Error("unsupported gate");
    }
    p.gate_lit_[gi] = r;
  };
  // iterative post-order over the model gates reachable from the roots
  std::vector<uint8_t> state(model.gates.size(), 0);
  auto ensure_gate = [&](uint32_t start) {
    std::vector<std::pair<uint32_t, bool>> st{{start, false}};
    while (!st.empty()) {
      auto [g, expanded] = st.back();
      st.pop_back();
      if (expanded) {
        compute_gate(g);
        state[g] = 2;
        continue;
      }
      if (state[g] == 2) continue;
      if (state[g] == 1) throw Error("cycle through gate '" + model.gates[g].id + "'");
      state[g] = 1;
      st.push_back({g, true});
      for (auto& x : model.gates[g].inputs) {
        const ElemRef* r = model.find(x);
        if (r && r->kind == ElemKind::Gate) {
          if (state[r->index] == 1) throw Error("cycle through gate '" + x + "'");
          if (state[r->index] == 0) st.push_back({r->index, false});
        }
      }
    }
  };
  std::vector<std::string> wanted = roots;
  for (auto& o : opt.observable) wanted.push_back(o);
  for (auto& id : wanted) {
    const ElemRef* r = model.find(id);
    if (r && r->kind == ElemKind::Gate) ensure_gate(r->index);
  }
  for (auto& id : roots) p.roots_.push_back(event_lit(id));
  for (auto& g : p.gate_lit_)
    if (g == kNoLit) g = kNoLit;
  p.stats.gates_input = 0;
  for (auto& n : p.nodes_) p.stats.gates_input += (n.kind != Var && n.kind != Const);

  // Gates that are not observable (or roots) need not stay addressable.
  std::vector<uint8_t> is_observable_gate(model.gates.size(), 0);
  for (auto& o : opt.observable)
    if (const ElemRef* r = model.find(o); r && r->kind == ElemKind::Gate) is_observable_gate[r->index] = 1;
  for (size_t gi = 0; gi < model.gates.size(); ++gi)
    if (!is_observable_gate[gi]) p.gate_lit_[gi] = kNoLit;
  p.compact();
  if (opt.coalesce) {
    std::vector<uint8_t> keep(p.nodes_.size(), 1);  // every remaining gate_lit is observable
    p.coalesce_pass(keep);
  }
  if (opt.optimize) {
    size_t edges = 0;
    for (auto& nd : p.nodes_) edges += nd.args.size();
    p.stats.p9_size = p.nodes_.size() + edges;
    for (int round = 0; round < 3 && p.boolean_optimization_pass(); ++round) {
      if (opt.coalesce) {
        std::vector<uint8_t> keep(p.nodes_.size(), 1);
        p.coalesce_pass(keep);
      }
    }
  }
  // P7, P8 and P6 regroup arguments; the variable orders stay those of the graph before them
  // (global_positions), unless FTA_REGROUP_ORDERS=after (orders of the graph after P7/P8).
  static const bool kOrdersAfter = [] {
    const char* e = std::getenv("FTA_REGROUP_ORDERS");
    return e && std::strcmp(e, "after") == 0;
  }();
  const bool p6 = opt.modules && opt.new_modules;
  bool regrouped = false;
  auto snapshot_orders = [&] {
    std::vector<std::vector<uint32_t>> pos, end;
    // (research hook FTA_DUMP_STUDY: all orders, see build_modules; the wanted ones are unchanged)
    p.global_positions(std::getenv("FTA_DUMP_STUDY") ? PdagOptions::all_orders() : wanted_orders(opt), pos, end);
    p.atom_rank_.assign(4, {});
    for (size_t k = 0; k < 4; ++k) {
      if (pos[k].empty()) continue;
      p.atom_rank_[k].assign(p.atom_var_.size(), UINT32_MAX);
      for (uint32_t u = 1; u < p.nodes_.size(); ++u)
        if (p.nodes_[u].kind == Var) p.atom_rank_[k][p.nodes_[u].atom] = pos[k][u];
    }
  };
  if ((opt.merge_common || opt.distributivity || p6) && !kOrdersAfter) snapshot_orders();
  if (opt.merge_common)  // P7, as in SCRAM: AND gates, then OR gates; nested groups in later rounds
    for (int round = 0; round < 3; ++round) {
      const bool ma = p.merge_common_args_pass(And);
      const bool mo = p.merge_common_args_pass(Or);
      regrouped |= ma || mo;
      if (!ma && !mo) break;
    }
  if (opt.distributivity)  // P8
    for (int round = 0; round < 3 && p.distributivity_pass(); ++round) regrouped = true;
  if (regrouped && opt.coalesce) {
    std::vector<uint8_t> keep(p.nodes_.size(), 1);
    p.coalesce_pass(keep);
  }
  bool p6_changed = false;
  if (p6) {
    if (kOrdersAfter) snapshot_orders();
    p6_changed = p.create_modules(opt.module_min_vars);
  }
  if (kOrdersAfter ? !p6_changed : !(regrouped || p6_changed)) p.atom_rank_.clear();
  // coherence: no negative literal anywhere, no XOR
  p.coherent_ = true;
  for (Lit r : p.roots_)
    if (r != kNoLit && lit_neg(r) && lit_node(r) != 0) p.coherent_ = false;
  for (auto& n : p.nodes_) {
    if (n.kind == Xor) p.coherent_ = false;
    for (Lit a : n.args)
      if (lit_neg(a)) p.coherent_ = false;
  }
  std::vector<uint8_t> observable_node(p.nodes_.size(), 0);
  for (Lit g : p.gate_lit_)
    if (g != kNoLit) observable_node[lit_node(g)] = 1;
  p.build_modules(opt, observable_node);
  for (auto& n : p.nodes_) {
    if (n.kind == Var) p.stats.vars++;
    else if (n.kind != Const) p.stats.gates++;
  }
  return p;
}

}  // namespace vibefta
