// BDD package: adjacent level swaps and sifting keep functions and canonical form; the sparse and
// dense forms of the computed caches behave identically.
#include <cstdint>
#include <random>
#include <set>
#include <tuple>
#include <vector>

#include "doctest.h"
#include "vibefta/bdd.hpp"

using namespace vibefta;
using Edge = Bdd::Edge;

namespace {

/// Value of edge e under an assignment of the variables (bit v of `a` = value of variable v).
bool eval(const Bdd& b, Edge e, uint32_t a) {
  uint32_t c = e & 1u, i = e >> 1;
  while (i) {
    const Bdd::Node& n = b.node(i);
    Edge ch = ((a >> b.var_at_level(n.level)) & 1u) ? n.hi : n.lo;
    c ^= ch & 1u;
    i = ch >> 1;
  }
  return c == 0;
}

std::vector<uint8_t> truth_table(const Bdd& b, Edge e, uint32_t nvars) {
  std::vector<uint8_t> t(size_t(1) << nvars);
  for (uint32_t a = 0; a < t.size(); ++a) t[a] = eval(b, e, a);
  return t;
}

/// Checks the canonical form of everything reachable from roots; returns the number of nodes.
size_t check_canonical(const Bdd& b, const std::vector<Edge>& roots) {
  std::set<uint32_t> seen;
  std::set<std::tuple<uint32_t, Edge, Edge>> keys;
  std::vector<uint32_t> st;
  for (Edge r : roots)
    if ((r >> 1) && seen.insert(r >> 1).second) st.push_back(r >> 1);
  while (!st.empty()) {
    uint32_t i = st.back();
    st.pop_back();
    const Bdd::Node& n = b.node(i);
    REQUIRE(n.level < b.num_vars());
    CHECK(n.lo != n.hi);              // reduced
    CHECK((n.hi & 1u) == 0);          // regular high edge
    CHECK(b.level(n.lo) > n.level);   // ordered (terminal level is the maximum)
    CHECK(b.level(n.hi) > n.level);
    CHECK(keys.insert({n.level, n.lo, n.hi}).second);  // no duplicate nodes
    for (Edge c : {n.lo, n.hi})
      if ((c >> 1) && seen.insert(c >> 1).second) st.push_back(c >> 1);
  }
  return seen.size();
}

/// Random formula as a list of operations; replayable in any manager with a variable map.
struct Formula {
  struct Op {
    int kind;  // 0 and, 1 or, 2 xor, 3 ite, 4 atleast(2 of 3)
    uint32_t a, b, c;
    uint8_t neg;
  };
  uint32_t nvars;
  std::vector<Op> ops;
  std::vector<uint32_t> outputs;  // indices into values (vars first, then ops)
};

Formula random_formula(uint32_t seed, uint32_t nvars, uint32_t nops, uint32_t nout) {
  std::mt19937 rng(seed);  // raw output only: deterministic on every platform
  Formula f;
  f.nvars = nvars;
  for (uint32_t k = 0; k < nops; ++k) {
    uint32_t n = nvars + k;
    f.ops.push_back({(int)(rng() % 5), (uint32_t)(rng() % n), (uint32_t)(rng() % n), (uint32_t)(rng() % n),
                     (uint8_t)(rng() % 8)});
  }
  for (uint32_t k = 0; k < nout; ++k) f.outputs.push_back(nvars + nops - 1 - (uint32_t)(rng() % std::min(nops, 8u)));
  return f;
}

/// Builds the formula; variable v of the formula is manager variable vmap[v].
std::vector<Edge> build(Bdd& b, const Formula& f, const std::vector<uint32_t>& vmap) {
  std::vector<Edge> val;
  for (uint32_t v = 0; v < f.nvars; ++v) val.push_back(b.var(vmap[v]));
  for (const auto& op : f.ops) {
    Edge x = val[op.a] ^ (op.neg & 1u), y = val[op.b] ^ ((op.neg >> 1) & 1u), z = val[op.c] ^ ((op.neg >> 2) & 1u);
    Edge r = 0;
    switch (op.kind) {
      case 0: r = b.And(x, y); break;
      case 1: r = b.Or(x, y); break;
      case 2: r = b.Xor(x, y); break;
      case 3: r = b.Ite(x, y, z); break;
      default: r = b.AtLeast(2, {x, y, z}); break;
    }
    val.push_back(r);
  }
  std::vector<Edge> out;
  for (uint32_t o : f.outputs) out.push_back(val[o]);
  return out;
}

std::vector<uint32_t> identity(uint32_t n) {
  std::vector<uint32_t> v(n);
  for (uint32_t i = 0; i < n; ++i) v[i] = i;
  return v;
}

/// Size of the same functions built from scratch in a fresh manager with b's current order.
size_t fresh_size(const Bdd& b, const Formula& f) {
  Bdd fresh;
  std::vector<uint32_t> vmap(f.nvars);
  for (uint32_t v = 0; v < f.nvars; ++v) vmap[v] = b.level_of_var(v);  // fresh variable = level
  for (uint32_t v = 0; v < f.nvars; ++v) fresh.var(v);
  std::vector<Edge> out = build(fresh, f, vmap);
  return check_canonical(fresh, out);
}

}  // namespace

TEST_CASE("BDD: adjacent swaps keep functions and canonical form") {
  for (uint32_t seed = 1; seed <= 40; ++seed) {
    const uint32_t n = 4 + seed % 6;
    Formula f = random_formula(seed, n, 30, 3);
    Bdd b;
    std::vector<Edge> roots = build(b, f, identity(n));
    std::vector<std::vector<uint8_t>> tt;
    for (Edge r : roots) tt.push_back(truth_table(b, r, n));
    const size_t size0 = check_canonical(b, roots);
    std::mt19937 rng(seed);
    for (int k = 0; k < 25; ++k) {
      uint32_t lvl = (uint32_t)(rng() % (n - 1));
      b.swap_adjacent(roots, lvl);
      CHECK(b.live_nodes() == check_canonical(b, roots) + 1);  // exact size (+ terminal)
      CHECK(check_canonical(b, roots) == fresh_size(b, f));    // the unique ROBDD of this order
      for (size_t r = 0; r < roots.size(); ++r) CHECK(truth_table(b, roots[r], n) == tt[r]);
      b.swap_adjacent(roots, lvl);  // swapping back restores the size
      CHECK(check_canonical(b, roots) == fresh_size(b, f));
      b.swap_adjacent(roots, lvl);
    }
    // the manager keeps working after reordering
    Edge g = b.And(roots[0], roots[1] ^ 1u);
    for (uint32_t a = 0; a < (1u << n); ++a) CHECK(eval(b, g, a) == (tt[0][a] && !tt[1][a]));
    (void)size0;
  }
}

TEST_CASE("BDD: sifting keeps functions, is canonical and never grows") {
  for (uint32_t seed = 100; seed < 160; ++seed) {
    const uint32_t n = 6 + seed % 5;
    Formula f = random_formula(seed, n, 40, 4);
    for (bool converge : {false, true}) {
      Bdd b;
      std::vector<Edge> roots = build(b, f, identity(n));
      std::vector<std::vector<uint8_t>> tt;
      for (Edge r : roots) tt.push_back(truth_table(b, r, n));
      const size_t before = check_canonical(b, roots);
      Bdd::SiftOptions so;
      so.converge = converge;
      Bdd::SiftStats st = b.sift(roots, so);
      const size_t after = check_canonical(b, roots);
      CHECK(st.before == before + 1);
      CHECK(st.after == after + 1);
      CHECK(after <= before);
      CHECK(after == fresh_size(b, f));
      for (size_t r = 0; r < roots.size(); ++r) CHECK(truth_table(b, roots[r], n) == tt[r]);
      // operations, GC and a second sift after reordering
      Edge g = b.Or(b.And(roots[0], roots[1]), roots[2] ^ 1u);
      std::vector<Edge> roots2 = roots;
      roots2.push_back(g);
      b.gc(roots2);
      b.sift(roots2, so);
      check_canonical(b, roots2);
      for (uint32_t a = 0; a < (1u << n); ++a) CHECK(eval(b, g, a) == ((tt[0][a] && tt[1][a]) || !tt[2][a]));
      for (size_t r = 0; r < roots.size(); ++r) CHECK(truth_table(b, roots[r], n) == tt[r]);
    }
  }
}

TEST_CASE("BDD: sifting finds the linear order of (x1 y1) + ... + (xn yn)") {
  const uint32_t n = 8;  // order x1..xn y1..yn has 2^(n+1)-ish nodes; interleaved has 2n
  Bdd b;
  for (uint32_t v = 0; v < 2 * n; ++v) b.var(v);
  Edge f = Bdd::ZERO;
  for (uint32_t i = 0; i < n; ++i) f = b.Or(f, b.And(b.var(i), b.var(n + i)));
  b.gc({f});
  const size_t before = b.live_nodes() - 1;
  CHECK(before > 100);
  Bdd::SiftOptions so;
  so.converge = true;
  b.sift({f}, so);
  CHECK(b.live_nodes() - 1 == 2 * n);
  for (uint32_t i = 0; i < n; ++i)  // partners are adjacent
    CHECK((b.level_of_var(i) > b.level_of_var(n + i) ? b.level_of_var(i) - b.level_of_var(n + i)
                                                      : b.level_of_var(n + i) - b.level_of_var(i)) == 1);
}

TEST_CASE("BDD: sifting is deterministic and respects the work budget") {
  Formula f = random_formula(7, 10, 60, 3);
  std::vector<uint32_t> order[2];
  Bdd::SiftStats st[2];
  for (int run = 0; run < 2; ++run) {
    Bdd b;
    std::vector<Edge> roots = build(b, f, identity(10));
    b.And(roots[0], roots[1]);  // garbage that sift must collect
    st[run] = b.sift(roots, Bdd::SiftOptions{});
    for (uint32_t l = 0; l < 10; ++l) order[run].push_back(b.var_at_level(l));
  }
  CHECK(order[0] == order[1]);
  CHECK(st[0].after == st[1].after);
  CHECK(st[0].swaps == st[1].swaps);
  // a tiny work budget stops early but keeps everything correct
  Bdd b;
  std::vector<Edge> roots = build(b, f, identity(10));
  std::vector<std::vector<uint8_t>> tt;
  for (Edge r : roots) tt.push_back(truth_table(b, r, 10));
  Bdd::SiftOptions so;
  so.max_work = 50;
  Bdd::SiftStats s = b.sift(roots, so);
  CHECK(s.swaps < st[0].swaps);
  check_canonical(b, roots);
  for (size_t r = 0; r < roots.size(); ++r) CHECK(truth_table(b, roots[r], 10) == tt[r]);
}

TEST_CASE("BDD: reorder_to reaches a given order, and back") {
  for (uint32_t seed = 200; seed < 220; ++seed) {
    const uint32_t n = 8;
    Formula f = random_formula(seed, n, 40, 3);
    Bdd b;
    std::vector<Edge> roots = build(b, f, identity(n));
    std::vector<std::vector<uint8_t>> tt;
    for (Edge r : roots) tt.push_back(truth_table(b, r, n));
    const size_t size0 = check_canonical(b, roots);
    std::vector<uint32_t> target = identity(n);
    std::mt19937 rng(seed);
    for (uint32_t i = n - 1; i > 0; --i) std::swap(target[i], target[rng() % (i + 1)]);
    b.reorder_to(roots, target);
    for (uint32_t l = 0; l < n; ++l) CHECK(b.var_at_level(l) == target[l]);
    CHECK(check_canonical(b, roots) == fresh_size(b, f));
    for (size_t r = 0; r < roots.size(); ++r) CHECK(truth_table(b, roots[r], n) == tt[r]);
    b.reorder_to(roots, identity(n));
    CHECK(check_canonical(b, roots) == size0);
  }
}

TEST_CASE("BDD: sparse and dense computed caches give the same lookups, nodes and results") {
  // a: caches sparse until they fill (the default); b: dense from the start. Over resets (as between
  // modules), collections and table growth, every lookup must hit or miss alike, so the work
  // counters (which decide race attempts, circuit.cpp) and the node allocation are the same.
  size_t converted = 0, sparse = 0;
  for (uint32_t seed = 1; seed <= 12; ++seed) {
    const uint32_t nvars = 10 + seed % 7, nops = seed <= 4 ? 20 * seed : 200 + 150 * seed;  // small: stays sparse
    Formula f = random_formula(seed, nvars, nops, 4);
    Bdd a, b;
    b.dense_caches();
    for (int round = 0; round < 3; ++round) {
      a.reset();
      b.reset();
      std::vector<Edge> oa = build(a, f, identity(nvars)), ob = build(b, f, identity(nvars));
      CHECK(oa == ob);
      CHECK(a.counters().created == b.counters().created);
      CHECK(a.counters().and_lookups == b.counters().and_lookups);
      CHECK(a.counters().ite_lookups == b.counters().ite_lookups);
      CHECK(a.live_nodes() == b.live_nodes());
      a.gc(oa);
      b.gc(ob);
      std::vector<Edge> ra = build(a, f, identity(nvars)), rb = build(b, f, identity(nvars));
      CHECK(ra == oa);
      CHECK(rb == ob);
      CHECK(a.counters().and_lookups == b.counters().and_lookups);
      CHECK(a.counters().ite_lookups == b.counters().ite_lookups);
    }
    // same bytes: a's caches went dense as well (else at least one is still sparse)
    (a.memory_bytes() == b.memory_bytes() ? converted : sparse) += 1;
  }
  CHECK(converted > 0);  // both forms and the conversion were exercised
  CHECK(sparse > 0);
}
