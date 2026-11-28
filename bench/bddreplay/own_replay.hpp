// Replay of a trace on VibeFTA's own BDD package (used by own.cpp and tests/unit/test_trace.cpp).
// docs/BDD_TRACES.md. The package has no reference counts: garbage is collected (mark & sweep) from
// the live trace values when gc_due(), the policy VibeFTA uses between gates.
#pragma once

#include <limits>

#include "trace.hpp"
#include "vibefta/bdd.hpp"

namespace replay {

struct OwnConfig {
  uint32_t and_div = 2, ite_div = 8;  // computed caches = unique-table slots / div (defaults 2, 8)
  size_t memory_cap = 0;              // > 0: fail ("memory") when arena + table + caches exceed it
};

struct OwnGraph {
  const vibefta::Bdd& b;
  using Edge = vibefta::Bdd::Edge;
  bool terminal(Edge e) const { return (e >> 1) == 0; }
  bool value(Edge e) const { return e == vibefta::Bdd::ONE; }
  uint64_t key(Edge e) const { return e >> 1; }
  bool complemented(Edge e) const { return e & 1u; }
  uint32_t level(Edge e) const { return b.node(e >> 1).level; }
  Edge high(Edge e) const { return b.node(e >> 1).hi; }
  Edge low(Edge e) const { return b.node(e >> 1).lo; }
};

/// Init, timed build, untimed verification (Result::ok) — the protocol of every driver.
inline Result replay_own(const Trace& t, const OwnConfig& cfg) {
  using vibefta::Bdd;
  using Edge = Bdd::Edge;
  Result res;
  res.lib = "own";
  std::vector<Edge> val(t.nids, 0);
  std::vector<uint32_t> pos(t.nids, UINT32_MAX), live;  // live ids (the GC roots)
  std::vector<Edge> roots;
  live.reserve(1024);

  auto c0 = Clock::now();
  Bdd bdd(std::numeric_limits<size_t>::max());
  bdd.set_cache_divisors(cfg.and_div, cfg.ite_div);
  auto c1 = Clock::now();
  res.init_ms = ms(c0, c1);
  for (const Ins& x : t.ops) {
    Edge r;
    switch (x.op) {
      case VAR: r = bdd.var(x.a); break;
      case CONST: r = x.a ? Bdd::ONE : Bdd::ZERO; break;
      case NOT: r = val[x.a] ^ 1u; break;
      case AND: r = bdd.And(val[x.a], val[x.b]); break;
      case OR: r = bdd.Or(val[x.a], val[x.b]); break;
      case XOR: r = bdd.Xor(val[x.a], val[x.b]); break;
      case ITE: r = bdd.Ite(val[x.a], val[x.b], val[x.c]); break;
      case FREE: {
        const uint32_t p = pos[x.a];
        pos[live.back()] = p;
        live[p] = live.back();
        live.pop_back();
        pos[x.a] = UINT32_MAX;
        continue;
      }
    }
    val[x.r] = r;
    pos[x.r] = (uint32_t)live.size();
    live.push_back(x.r);
    if (bdd.gc_due()) {
      roots.clear();
      for (uint32_t id : live) roots.push_back(val[id]);
      bdd.maybe_gc(roots);
    }
    if (cfg.memory_cap && bdd.memory_bytes() > cfg.memory_cap) {
      res.error = "memory";
      break;
    }
  }
  res.build_ms = ms(c1, Clock::now());
  res.peak_nodes = bdd.peak_nodes();
  if (res.error.empty()) {
    std::vector<std::vector<Edge>> outs(t.modules.size());
    for (size_t m = 0; m < t.modules.size(); ++m)
      for (uint32_t id : t.modules[m].outputs) outs[m].push_back(val[id]);
    OwnGraph g{bdd};
    verify_and_report<OwnGraph, Edge>(t, g, outs, true, res);
  }
  return res;
}

}  // namespace replay
