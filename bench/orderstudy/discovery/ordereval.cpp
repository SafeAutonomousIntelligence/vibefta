// ordereval: BDD size of one fault-tree module under given variable orders (variable-order study,
// bench/orderstudy/README.md). Reads module records (FTA_DUMP_STUDY format, core/src/circuit.cpp,
// each preceded by a line "key <id>") from stdin and writes one JSON line per module to stdout.
//
// For every order of a record ("horder <name> <perm>" and "order <label> <perm>" lines) the module is
// built with VibeFTA's own BDD package exactly as core/src/circuit.cpp build_module() does with a static
// order (same gate sequence, argument sorting, ATLEAST scheme, garbage collection between gates):
//   size = nodes of the final shared BDD of the module outputs incl. the terminal (= the circuit size
//          that VibeFTA reports), peak = maximum live nodes of the package during the build (garbage
//          included until it is collected, as in VibeFTA), capped = the node cap was hit.
// Options:
//   --cap N          node cap per build (default 16000000)
//   --sift           sift to convergence (own package, Rudell's sifting, max_growth 1.2, up to 50
//                    passes) from the order with the smallest size; work cap --sift-work (node visits)
//   --sift-each      sift to convergence from every finished order ("sifts" in the output)
//   --profile        nodes per level of the final BDD for every finished order ("prof", top level first)
//   --exact N        exact minimum size (Friedman & Supowit dynamic programming over variable subsets,
//                    on truth tables) for modules with at most N inputs; --exact-mem MB (default 2000)
//                    and --exact-time S (default 600) cap it; pruned with the best size found so far
//   --exact-noub     no upper bound (no pruning; worst-case cost of the exact search)
//   --only-exact     skip the per-order builds except the check of the exact order
//   --time-cap S     wall-time cap per build (default 20 s; checked every 16 gates, and every build runs in a child
//                    process killed after 1.5 S, sifting after 12 S; recorded as capped "time")
// Deterministic except the reported times (ms) and the time cap of --exact.
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

#include <sys/wait.h>
#include <unistd.h>
#include <cmath>

#include "vibefta/bdd.hpp"

using vibefta::Bdd;
using vibefta::BudgetExceeded;

namespace {

struct Gate {
  std::string op;
  uint32_t k = 0;
  std::vector<long> lits;
};

struct Module {
  std::string key;
  uint32_t n = 0;
  std::vector<Gate> gates;
  std::vector<long> outputs;
  std::vector<std::pair<std::string, std::vector<uint32_t>>> orders;
};

double ms_since(std::chrono::steady_clock::time_point t0) {
  return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}

bool read_module(std::istream& in, Module& m) {
  std::string line;
  m = Module{};
  bool started = false;
  while (std::getline(in, line)) {
    std::istringstream s(line);
    std::string tag;
    s >> tag;
    if (tag == "key") {
      s >> m.key;
      started = true;
    } else if (tag == "module") {
      std::string w;
      long a, b;
      s >> a >> b >> w >> m.n;
    } else if (tag == "horder" || tag == "order") {
      std::string name;
      s >> name;
      std::vector<uint32_t> p;
      long x;
      while (s >> x) p.push_back((uint32_t)x);
      m.orders.push_back({tag == "horder" ? name : "order:" + name, p});
    } else if (tag == "gate") {
      Gate g;
      size_t cnt;
      s >> g.op >> g.k >> cnt;
      long x;
      for (size_t i = 0; i < cnt && (s >> x); ++i) g.lits.push_back(x);
      m.gates.push_back(std::move(g));
    } else if (tag == "output") {
      long x;
      s >> x;
      m.outputs.push_back(x);
    } else if (tag == "end") {
      if (started) return true;
    }
  }
  return false;
}

struct BuildResult {
  bool capped = false, time_capped = false;
  size_t size = 0, peak = 0;
  double ms = 0;
  std::vector<uint32_t> order;  // final order (after sifting), input indices, top first
  size_t sift_before = 0, sift_swaps = 0, sift_passes = 0, sift_work = 0;
  bool sift_capped = false;
  std::vector<uint32_t> prof;  // nodes per level of the final BDD (level = position in the order), --profile
};

size_t count_size(const Bdd& bdd, const std::vector<Bdd::Edge>& outs) {
  std::vector<uint32_t> st, seen_list;
  std::unordered_map<uint32_t, uint8_t> seen;
  for (Bdd::Edge e : outs) st.push_back(e >> 1);
  size_t n = 1;  // terminal
  while (!st.empty()) {
    uint32_t u = st.back();
    st.pop_back();
    if (u == 0 || seen.count(u)) continue;
    seen[u] = 1;
    ++n;
    st.push_back(bdd.node(u).lo >> 1);
    st.push_back(bdd.node(u).hi >> 1);
  }
  return n;
}

/// build_module() of core/src/circuit.cpp with OwnOps and a static order; optional final sifting.
bool want_profile = false;

BuildResult build(const Module& m, const std::vector<uint32_t>& order, size_t cap, bool sift, size_t sift_work,
                  double time_cap_s = 0) {
  BuildResult r;
  const auto t0 = std::chrono::steady_clock::now();
  Bdd bdd(cap);
  bdd.set_budget(cap);
  bdd.reset();
  const uint32_t n = m.n;
  const size_t G = m.gates.size();
  std::unordered_map<uint32_t, Bdd::Edge> value;  // ref -> edge
  for (uint32_t slot = 0; slot < order.size(); ++slot) value[order[slot]] = bdd.var(slot);
  std::unordered_map<uint32_t, uint32_t> uses;
  for (const Gate& g : m.gates)
    for (long a : g.lits) uses[(uint32_t)(a >> 1)]++;
  for (long o : m.outputs) uses[(uint32_t)(o >> 1)] += 1u << 30;
  auto arg_edge = [&](long a) -> Bdd::Edge { return value.at((uint32_t)(a >> 1)) ^ (uint32_t)(a & 1); };
  std::vector<Bdd::Edge> live, args;
  try {
    for (size_t gi = 0; gi < G; ++gi) {
      const Gate& g = m.gates[gi];
      args.clear();
      for (long a : g.lits) args.push_back(arg_edge(a));
      Bdd::Edge res;
      if (g.op == "and" || g.op == "or") {
        std::stable_sort(args.begin(), args.end(), [&](Bdd::Edge a, Bdd::Edge b) { return bdd.level(a) > bdd.level(b); });
        const bool is_or = g.op == "or";
        res = is_or ? Bdd::ZERO : Bdd::ONE;
        for (Bdd::Edge e : args) res = is_or ? bdd.Or(res, e) : bdd.And(res, e);
      } else if (g.op == "atleast") {
        res = bdd.AtLeast(g.k, args);
      } else if (g.op == "xor") {
        res = bdd.Xor(args[0], args[1]);
      } else {
        throw std::runtime_error("unknown gate " + g.op);
      }
      value[(uint32_t)(n + gi)] = res;
      for (long a : g.lits) {
        auto it = uses.find((uint32_t)(a >> 1));
        if (it != uses.end() && --it->second == 0) value.erase(it->first);
      }
      live.clear();
      for (auto& kv : value) live.push_back(kv.second);
      bdd.maybe_gc(live);
      if (time_cap_s > 0 && (gi & 15) == 15 && ms_since(t0) > time_cap_s * 1000) {
        r.time_capped = true;
        throw BudgetExceeded("time cap");
      }
    }
  } catch (const BudgetExceeded&) {
    r.capped = true;
    r.peak = bdd.peak_nodes();
    r.ms = ms_since(t0);
    return r;
  }
  std::vector<Bdd::Edge> outs;
  for (long o : m.outputs) outs.push_back(arg_edge(o));
  r.peak = bdd.peak_nodes();
  r.size = count_size(bdd, outs);
  r.order = order;
  if (want_profile) {
    r.prof.assign(n, 0);
    std::vector<uint32_t> st;
    std::unordered_map<uint32_t, uint8_t> seen;
    for (Bdd::Edge e : outs) st.push_back(e >> 1);
    while (!st.empty()) {
      uint32_t u = st.back();
      st.pop_back();
      if (u == 0 || seen.count(u)) continue;
      seen[u] = 1;
      if (bdd.node(u).level < n) r.prof[bdd.node(u).level]++;
      st.push_back(bdd.node(u).lo >> 1);
      st.push_back(bdd.node(u).hi >> 1);
    }
  }
  if (sift && bdd.num_vars() > 1) {
    value.clear();
    Bdd::SiftOptions so;
    so.converge = true;
    so.max_passes = 50;
    so.max_work = sift_work;
    Bdd::SiftStats st = bdd.sift(outs, so);
    r.sift_before = r.size;
    r.sift_swaps = st.swaps;
    r.sift_passes = st.passes;
    r.sift_work = st.work;
    r.sift_capped = sift_work && st.work >= sift_work;
    r.size = count_size(bdd, outs);
    r.order.clear();
    for (uint32_t l = 0; l < bdd.num_vars(); ++l) r.order.push_back(order[bdd.var_at_level(l)]);
  }
  r.ms = ms_since(t0);
  return r;
}

// ---------------- exact minimum (Friedman & Supowit 1990) on truth tables ----------------
//
// The number of nodes labelled x when the variables of S are above x (in any order) is the number of
// distinct subfunctions f|S=a (over all outputs, up to complement: complement edges) that depend on x
// (Sieling & Wegener). min over orders = shortest path over the subset lattice; the cofactor sets of
// each subset are kept as truth tables over the remaining variables, layer by layer.

constexpr uint64_t M[6] = {0x5555555555555555ull, 0x3333333333333333ull, 0x0F0F0F0F0F0F0F0Full,
                           0x00FF00FF00FF00FFull, 0x0000FFFF0000FFFFull, 0x00000000FFFFFFFFull};

inline uint64_t compress(uint64_t x, int p) {  // x masked by M[p]: pack the kept blocks into the low 32 bits
  for (int s = p; s < 5; ++s) x = (x | (x >> (1u << s))) & M[s + 1];
  return x;
}

inline size_t words_of(int m) { return m <= 6 ? 1 : (size_t)1 << (m - 6); }

/// Splits table t over m variables on the variable at position p: t0 (p = 0), t1 (p = 1), m-1 variables.
void split(const uint64_t* t, int m, int p, uint64_t* t0, uint64_t* t1) {
  if (m <= 6) {
    const uint64_t w = t[0];
    t0[0] = compress(w & M[p], p);
    t1[0] = compress((w >> (1u << p)) & M[p], p);
    return;
  }
  const size_t W = words_of(m);
  if (p >= 6) {
    const int q = p - 6;
    const size_t bit = (size_t)1 << q;
    for (size_t i = 0, j = 0; i < W; ++i) {
      if (i & bit) continue;
      t0[j] = t[i];
      t1[j] = t[i | bit];
      ++j;
    }
    return;
  }
  for (size_t i = 0; i < W / 2; ++i) {
    const uint64_t a = t[2 * i], b = t[2 * i + 1];
    t0[i] = compress(a & M[p], p) | (compress(b & M[p], p) << 32);
    t1[i] = compress((a >> (1u << p)) & M[p], p) | (compress((b >> (1u << p)) & M[p], p) << 32);
  }
}

void normalize(uint64_t* t, int m) {  // complement so that bit 0 is 0 (one representative per {g, not g})
  if (!(t[0] & 1u)) return;
  const size_t W = words_of(m);
  const uint64_t valid = m >= 6 ? ~0ull : ((1ull << (1u << m)) - 1);
  for (size_t i = 0; i < W; ++i) t[i] = ~t[i] & valid;
}

uint64_t hash_words(const uint64_t* t, size_t W) {
  uint64_t h = 1469598103934665603ull;
  for (size_t i = 0; i < W; ++i) {
    h ^= t[i] + 0x9E3779B97F4A7C15ull + (h << 6) + (h >> 2);
    h *= 1099511628211ull;
  }
  return h;
}

struct Layer {  // subsets of one size: mask, best size of the levels above, cofactor tables
  std::vector<uint32_t> mask;
  std::vector<uint32_t> best;
  std::vector<std::vector<uint64_t>> tables;  // concatenated tables (words_of(n - k) words each)
};

struct ExactResult {
  std::string status;  // ok | capped_memory | capped_time | too_large
  size_t size = 0;     // incl. terminal
  std::vector<uint32_t> order;
  double ms = 0;
  size_t peak_mb = 0;
  size_t subsets = 0, pruned = 0;
};

ExactResult exact(const Module& m, size_t upper_size, const std::vector<uint32_t>& upper_order, size_t mem_cap_mb,
                  double time_cap_s) {
  ExactResult R;
  const auto t0 = std::chrono::steady_clock::now();
  const int n = (int)m.n;
  if (n > 26) {
    R.status = "too_large";
    return R;
  }
  const size_t W = words_of(n);
  // truth tables of the outputs (bit b: input i = bit i of b)
  std::vector<std::vector<uint64_t>> val(n + m.gates.size());
  std::vector<uint32_t> uses(n + m.gates.size(), 0);
  for (const Gate& g : m.gates)
    for (long a : g.lits) uses[a >> 1]++;
  for (long o : m.outputs) uses[o >> 1] += 1u << 30;
  const uint64_t validn = n >= 6 ? ~0ull : ((1ull << (1u << n)) - 1);
  for (int i = 0; i < n; ++i) {
    val[i].assign(W, 0);
    for (size_t w = 0; w < W; ++w) {
      if (i >= 6) val[i][w] = (w >> (i - 6)) & 1 ? ~0ull : 0ull;
      else val[i][w] = ~M[i] & validn;
    }
  }
  auto lit = [&](long a, std::vector<uint64_t>& out) {
    out = val[a >> 1];
    if (a & 1)
      for (auto& x : out) x = ~x & validn;
  };
  std::vector<uint64_t> acc, tmp;
  for (size_t gi = 0; gi < m.gates.size(); ++gi) {
    const Gate& g = m.gates[gi];
    if (g.op == "and" || g.op == "or" || g.op == "xor") {
      lit(g.lits[0], acc);
      for (size_t j = 1; j < g.lits.size(); ++j) {
        lit(g.lits[j], tmp);
        for (size_t w = 0; w < W; ++w)
          acc[w] = g.op == "and" ? (acc[w] & tmp[w]) : g.op == "or" ? (acc[w] | tmp[w]) : (acc[w] ^ tmp[w]);
      }
    } else {  // atleast k: counters cnt[j] = "at least j" by dynamic programming over the arguments
      std::vector<std::vector<uint64_t>> cnt(g.k + 1, std::vector<uint64_t>(W, 0));
      for (auto& x : cnt[0]) x = validn;
      for (long a : g.lits) {
        lit(a, tmp);
        for (uint32_t j = g.k; j >= 1; --j)
          for (size_t w = 0; w < W; ++w) cnt[j][w] |= cnt[j - 1][w] & tmp[w];
      }
      acc = cnt[g.k];
    }
    val[n + gi] = acc;
    for (long a : g.lits)
      if (--uses[a >> 1] == 0 && (size_t)(a >> 1) >= (size_t)n) std::vector<uint64_t>().swap(val[a >> 1]);
  }
  // initial cofactor set: the outputs, normalized, deduplicated
  Layer cur;
  cur.mask.push_back(0);
  cur.best.push_back(0);
  cur.tables.emplace_back();
  {
    std::unordered_map<uint64_t, std::vector<size_t>> seen;
    for (long o : m.outputs) {
      lit(o, tmp);
      normalize(tmp.data(), n);
      uint64_t h = hash_words(tmp.data(), W);
      bool dup = false;
      for (size_t idx : seen[h])
        if (!std::memcmp(&cur.tables[0][idx * W], tmp.data(), W * 8)) dup = true;
      if (dup) continue;
      seen[h].push_back(cur.tables[0].size() / W);
      cur.tables[0].insert(cur.tables[0].end(), tmp.begin(), tmp.end());
    }
  }
  // essential variables (lower bound: one node per essential variable below)
  std::vector<uint8_t> essential(n, 0);
  {
    std::vector<uint64_t> a(W), b(W);
    const size_t cnt = cur.tables[0].size() / W;
    for (int x = 0; x < n; ++x) {
      std::vector<uint64_t> t0(words_of(n - 1)), t1(words_of(n - 1));
      for (size_t i = 0; i < cnt && !essential[x]; ++i) {
        split(&cur.tables[0][i * W], n, x, t0.data(), t1.data());
        if (t0 != t1) essential[x] = 1;
      }
    }
  }
  // the upper bound meets the lower bound (one node per essential variable): it is optimal
  {
    size_t ne = 0;
    for (int x = 0; x < n; ++x) ne += essential[x];
    if (upper_size && upper_size - 1 == ne) {
      R.status = "ok_lower_bound";
      R.size = upper_size;
      R.order = upper_order;
      R.ms = ms_since(t0);
      return R;
    }
  }
  const uint32_t full = n == 32 ? ~0u : ((1u << n) - 1);
  std::vector<uint8_t> parent((size_t)1 << n, 0xFF);
  const size_t UB = upper_size ? upper_size - 1 : SIZE_MAX;  // internal nodes
  size_t peak_words = 0;
  for (int k = 0; k < n; ++k) {
    const int mrem = n - k;  // variables remaining in the tables of layer k
    const size_t Wc = words_of(mrem), Wn = words_of(mrem - 1);
    Layer nxt;
    std::unordered_map<uint32_t, uint32_t> where;
    size_t words_cur = 0, words_nxt = 0;
    for (auto& t : cur.tables) words_cur += t.size();
    std::vector<uint64_t> s0(Wn), s1(Wn);
    for (size_t e = 0; e < cur.mask.size(); ++e) {
      const uint32_t S = cur.mask[e];
      const std::vector<uint64_t>& tabs = cur.tables[e];
      const size_t cnt = tabs.size() / Wc;
      // positions of the remaining variables
      int pos = 0;
      for (int x = 0; x < n; ++x) {
        if (S >> x & 1u) continue;
        const int p = pos++;
        const uint32_t T = S | (1u << x);
        auto it = where.find(T);
        const bool create = it == where.end();
        size_t cost = 0;
        std::vector<uint64_t> out;
        std::unordered_map<uint64_t, std::vector<uint32_t>> seen;
        auto add = [&](std::vector<uint64_t>& v) {
          normalize(v.data(), mrem - 1);
          uint64_t h = hash_words(v.data(), Wn);
          auto& lst = seen[h];
          for (uint32_t idx : lst)
            if (!std::memcmp(&out[(size_t)idx * Wn], v.data(), Wn * 8)) return;
          lst.push_back((uint32_t)(out.size() / Wn));
          out.insert(out.end(), v.begin(), v.end());
        };
        for (size_t i = 0; i < cnt; ++i) {
          split(&tabs[i * Wc], mrem, p, s0.data(), s1.data());
          if (s0 != s1) ++cost;
          if (create) {
            add(s0);
            add(s1);
          }
        }
        const uint32_t nb = cur.best[e] + (uint32_t)cost;
        if (create) {
          where[T] = (uint32_t)nxt.mask.size();
          nxt.mask.push_back(T);
          nxt.best.push_back(nb);
          words_nxt += out.size();
          nxt.tables.push_back(std::move(out));
          parent[T] = (uint8_t)x;
        } else if (nb < nxt.best[it->second]) {
          nxt.best[it->second] = nb;
          parent[T] = (uint8_t)x;
        }
        peak_words = std::max(peak_words, words_cur + words_nxt);
        if ((words_cur + words_nxt) * 8 > mem_cap_mb * 1048576ull) {
          R.status = "capped_memory";
          R.ms = ms_since(t0);
          R.peak_mb = peak_words * 8 / 1048576;
          return R;
        }
      }
      if (ms_since(t0) > time_cap_s * 1000) {
        R.status = "capped_time";
        R.ms = ms_since(t0);
        R.peak_mb = peak_words * 8 / 1048576;
        return R;
      }
    }
    R.subsets += nxt.mask.size();
    // prune: best so far + one node per essential variable still below > upper bound
    Layer kept;
    for (size_t e = 0; e < nxt.mask.size(); ++e) {
      size_t lb = 0;
      for (int x = 0; x < n; ++x)
        if (!(nxt.mask[e] >> x & 1u) && essential[x]) ++lb;
      if (nxt.best[e] + lb > UB) {
        ++R.pruned;
        continue;
      }
      kept.mask.push_back(nxt.mask[e]);
      kept.best.push_back(nxt.best[e]);
      kept.tables.push_back(std::move(nxt.tables[e]));
    }
    cur = std::move(kept);
    if (cur.mask.empty()) break;  // the upper bound is optimal
  }
  R.ms = ms_since(t0);
  R.peak_mb = peak_words * 8 / 1048576;
  if (cur.mask.empty() || cur.mask[0] != full) {
    R.status = "ok_upper_bound";  // nothing below the upper bound: the upper bound is the optimum
    R.size = upper_size;
    return R;
  }
  R.status = "ok";
  R.size = cur.best[0] + 1;
  std::vector<uint32_t> rev;
  for (uint32_t S = full; S;) {
    uint32_t x = parent[S];
    rev.push_back(x);
    S &= ~(1u << x);
  }
  R.order.assign(rev.rbegin(), rev.rend());
  return R;
}

std::string order_json(const std::vector<uint32_t>& o) {
  std::string s = "[";
  for (size_t i = 0; i < o.size(); ++i) s += (i ? "," : "") + std::to_string(o[i]);
  return s + "]";
}

/// build() in a child process killed by SIGALRM after hard_cap_s (a single BDD operation can run far
/// longer than its node count suggests, so the gate-level time check alone is not enough).
BuildResult build_forked(const Module& m, const std::vector<uint32_t>& order, size_t cap, bool sift, size_t sift_work,
                         double time_cap_s, double hard_cap_s) {
  const auto t0 = std::chrono::steady_clock::now();
  int fd[2];
  if (pipe(fd) != 0) return build(m, order, cap, sift, sift_work, time_cap_s);
  std::fflush(stdout);
  pid_t pid = fork();
  if (pid == 0) {
    close(fd[0]);
    alarm((unsigned)std::max(1.0, std::ceil(hard_cap_s)));
    BuildResult r = build(m, order, cap, sift, sift_work, time_cap_s);
    size_t hdr[10] = {r.capped, r.time_capped, r.size, r.peak, r.sift_before, r.sift_swaps,
                      r.sift_passes, r.sift_work, r.sift_capped, r.order.size()};
    std::string buf((const char*)hdr, sizeof hdr);
    buf.append((const char*)&r.ms, sizeof r.ms);
    buf.append((const char*)r.order.data(), r.order.size() * sizeof(uint32_t));
    for (size_t off = 0; off < buf.size();) {
      ssize_t w = write(fd[1], buf.data() + off, buf.size() - off);
      if (w <= 0) break;
      off += (size_t)w;
    }
    _exit(0);
  }
  close(fd[1]);
  std::string data;
  char tmp[65536];
  for (ssize_t n; (n = read(fd[0], tmp, sizeof tmp)) > 0;) data.append(tmp, (size_t)n);
  close(fd[0]);
  int status = 0;
  waitpid(pid, &status, 0);
  BuildResult r;
  if (!WIFEXITED(status) || data.size() < 10 * sizeof(size_t) + sizeof(double)) {
    r.capped = r.time_capped = true;
    r.sift_capped = true;
    r.ms = ms_since(t0);
    return r;
  }
  size_t hdr[10];
  std::memcpy(hdr, data.data(), sizeof hdr);
  r.capped = hdr[0], r.time_capped = hdr[1], r.size = hdr[2], r.peak = hdr[3], r.sift_before = hdr[4];
  r.sift_swaps = hdr[5], r.sift_passes = hdr[6], r.sift_work = hdr[7], r.sift_capped = hdr[8];
  std::memcpy(&r.ms, data.data() + sizeof hdr, sizeof r.ms);
  r.order.resize(hdr[9]);
  std::memcpy(r.order.data(), data.data() + sizeof hdr + sizeof r.ms, hdr[9] * sizeof(uint32_t));
  return r;
}

}  // namespace

int main(int argc, char** argv) {
  size_t cap = 16000000, sift_work = 500000000ull, exact_n = 0, exact_mem = 2000;
  double exact_time = 600, time_cap = 20;
  bool sift = false, only_exact = false, exact_noub = false, sift_each = false;
  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    auto next = [&]() { return std::string(i + 1 < argc ? argv[++i] : "0"); };
    if (a == "--cap") cap = std::stoull(next());
    else if (a == "--sift") sift = true;
    else if (a == "--sift-each") sift_each = true;
    else if (a == "--profile") want_profile = true;
    else if (a == "--sift-work") sift_work = std::stoull(next());
    else if (a == "--exact") exact_n = std::stoull(next());
    else if (a == "--exact-mem") exact_mem = std::stoull(next());
    else if (a == "--exact-time") exact_time = std::stod(next());
    else if (a == "--only-exact") only_exact = true;
    else if (a == "--exact-noub") exact_noub = true;
    else if (a == "--time-cap") time_cap = std::stod(next());
    else {
      std::fprintf(stderr, "unknown option %s\n", a.c_str());
      return 2;
    }
  }
  Module m;
  while (read_module(std::cin, m)) {
    std::string js = "{\"key\":\"" + m.key + "\",\"n\":" + std::to_string(m.n) + ",\"orders\":{";
    size_t best = 0;
    int best_k = -1;
    std::vector<uint32_t> best_order;
    std::vector<char> finished(m.orders.size(), 0);
    bool first = true;
    for (size_t k = 0; k < m.orders.size(); ++k) {
      if (only_exact) break;
      BuildResult r = build_forked(m, m.orders[k].second, cap, false, 0, time_cap, 1.5 * time_cap);
      js += std::string(first ? "" : ",") + "\"" + m.orders[k].first + "\":{";
      first = false;
      if (r.capped) js += std::string("\"capped\":\"") + (r.time_capped ? "time" : "nodes") + "\",\"peak\":" + std::to_string(r.peak);
      else js += "\"size\":" + std::to_string(r.size) + ",\"peak\":" + std::to_string(r.peak);
      if (!r.capped && want_profile) {
        BuildResult q = build(m, m.orders[k].second, cap, false, 0, 0);  // finished above, so it fits
        js += ",\"prof\":" + order_json(q.prof);
      }
      char buf[64];
      std::snprintf(buf, sizeof buf, ",\"ms\":%.3f}", r.ms);
      js += buf;
      if (!r.capped) finished[k] = 1;
      if (!r.capped && (best_k < 0 || r.size < best)) best = r.size, best_k = (int)k, best_order = m.orders[k].second;
    }
    js += "}";
    if (sift && best_k >= 0) {
      BuildResult r = build_forked(m, m.orders[best_k].second, cap, true, sift_work, time_cap, 12 * time_cap);
      if (r.capped) r.size = best, r.sift_capped = true, r.order = m.orders[best_k].second;  // rebuild hit a cap
      char buf[256];
      std::snprintf(buf, sizeof buf,
                    ",\"sift\":{\"from\":\"%s\",\"size\":%zu,\"before\":%zu,\"swaps\":%zu,\"passes\":%zu,\"work\":%zu,"
                    "\"capped\":%s,\"ms\":%.3f,\"order\":",
                    m.orders[best_k].first.c_str(), r.size, r.sift_before, r.sift_swaps, r.sift_passes, r.sift_work,
                    r.sift_capped ? "true" : "false", r.ms);
      js += buf + order_json(r.order) + "}";
      if (r.size < best) best = r.size, best_order = r.order;
    }
    if (sift_each) {
      // sifting to convergence from every finished order (several start orders -> several local optima)
      js += ",\"sifts\":{";
      bool f1 = true;
      for (size_t k = 0; k < m.orders.size(); ++k) {
        if (!finished[k]) continue;
        BuildResult r = build_forked(m, m.orders[k].second, cap, true, sift_work, time_cap, 12 * time_cap);
        if (r.capped) continue;
        char buf[160];
        std::snprintf(buf, sizeof buf, "%s\"%s\":{\"size\":%zu,\"before\":%zu,\"capped\":%s,\"order\":", f1 ? "" : ",",
                      m.orders[k].first.c_str(), r.size, r.sift_before, r.sift_capped ? "true" : "false");
        f1 = false;
        js += buf + order_json(r.order) + "}";
        if (r.size < best) best = r.size, best_order = r.order;
      }
      js += "}";
    }
    if (exact_n && m.n <= exact_n) {
      ExactResult e = exact(m, best_k >= 0 && !exact_noub ? best : 0, best_order, exact_mem, exact_time);
      char buf[256];
      std::snprintf(buf, sizeof buf, ",\"exact\":{\"status\":\"%s\",\"size\":%zu,\"ms\":%.3f,\"peak_mb\":%zu,\"subsets\":%zu,\"pruned\":%zu",
                    e.status.c_str(), e.size, e.ms, e.peak_mb, e.subsets, e.pruned);
      js += buf;
      if (e.status == "ok" || e.status == "ok_lower_bound") {
        // check: the BDD package gives the same size for the exact order
        BuildResult r = build(m, e.order, cap, false, 0);
        js += ",\"check_size\":" + std::to_string(r.capped ? 0 : r.size) + ",\"order\":" + order_json(e.order);
      }
      js += "}";
    }
    js += "}";
    std::printf("%s\n", js.c_str());
    std::fflush(stdout);
  }
  return 0;
}
