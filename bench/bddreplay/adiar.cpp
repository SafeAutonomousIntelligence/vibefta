// Replay driver: Adiar 2.1.1 (external-memory BDDs by levelized time-forward processing; MIT;
// TPIE LGPL-3.0). docs/BDD_TRACES.md. Adiar has no shared node table: every result is a separate
// reduced BDD file, so there is no unique table or computed cache to size, no complement edges
// (node counts are compared with the plain reference) and no explicit reference counting (a
// result is released when its last adiar::bdd handle is overwritten at `free`). Configs:
//   defaults  adiar_init(128 MiB), the value of Adiar's README/examples
//   equal     adiar_init(mem_mb)
// The temporary files go to $TMPDIR (inside the container).
#include <adiar/adiar.h>
#include <adiar/internal/io/node_ifstream.h>

#include "trace.hpp"

namespace {

// Untimed verification: read the nodes of f (top-down stream) and evaluate (P, Q) recursively.
struct Eval {
  const std::vector<std::pair<double, double>>& in;
  std::unordered_map<uint64_t, adiar::internal::node> nodes;
  std::unordered_map<uint64_t, std::pair<double, double>> memo;
  static uint64_t key(const adiar::internal::node::pointer_type& p) {
    return ((uint64_t)p.label() << 42) | (uint64_t)p.id();  // id: 41 bits
  }
  std::pair<double, double> at(const adiar::internal::node::pointer_type& p) {
    if (p.is_terminal()) return p.value() ? std::make_pair(1.0, 0.0) : std::make_pair(0.0, 1.0);
    const uint64_t k = key(p);
    auto it = memo.find(k);
    if (it != memo.end()) return it->second;
    const adiar::internal::node& n = nodes.at(k);
    auto [ph, qh] = at(n.high());
    auto [pl, ql] = at(n.low());
    auto [px, qx] = in[n.label()];
    std::pair<double, double> r{px * ph + qx * pl, px * qh + qx * ql};
    memo.emplace(k, r);
    return r;
  }
};

std::pair<double, double> prob(const adiar::bdd& f, const std::vector<std::pair<double, double>>& in) {
  if (adiar::bdd_isconst(f)) return adiar::bdd_istrue(f) ? std::make_pair(1.0, 0.0) : std::make_pair(0.0, 1.0);
  Eval ev{in, {}, {}};
  adiar::internal::node_ifstream<> s(f);
  bool first = true;
  adiar::internal::node::pointer_type root;
  while (s.can_pull()) {
    adiar::internal::node n = s.pull();
    if (first) root = n.uid(), first = false;
    ev.nodes.emplace(Eval::key(n.uid()), n);
  }
  return ev.at(root);
}

}  // namespace

int main(int argc, char** argv) {
  replay::Args args(argc, argv);
  replay::Result res;
  res.lib = "adiar";
  res.config = args.str("config", "defaults");
  const size_t mem = res.config == "defaults" ? (size_t)128 << 20 : replay::memory_bytes(args);
  // Adiar (TPIE) must be initialised before the trace is read: TPIE accounts every heap allocation
  // of the process (its memory manager), and allocating before tpie_init crashes. The trace
  // therefore counts against Adiar's memory limit (a few MB at most).
  auto c0 = replay::Clock::now();
  adiar::adiar_init(mem);
  auto c1 = replay::Clock::now();
  res.init_ms = replay::ms(c0, c1);
  const replay::Trace t = replay::load(args.trace);
  std::vector<adiar::bdd> val(t.nids);
  c1 = replay::Clock::now();
  try {
    for (const replay::Ins& x : t.ops) {
      switch (x.op) {
        case replay::VAR: val[x.r] = adiar::bdd_ithvar(x.a); break;
        case replay::CONST: val[x.r] = x.a ? adiar::bdd_true() : adiar::bdd_false(); break;
        case replay::NOT: val[x.r] = adiar::bdd_not(val[x.a]); break;
        case replay::AND: val[x.r] = adiar::bdd_and(val[x.a], val[x.b]); break;
        case replay::OR: val[x.r] = adiar::bdd_or(val[x.a], val[x.b]); break;
        case replay::XOR: val[x.r] = adiar::bdd_xor(val[x.a], val[x.b]); break;
        case replay::ITE: val[x.r] = adiar::bdd_ite(val[x.a], val[x.b], val[x.c]); break;
        case replay::FREE: val[x.a] = adiar::bdd(); break;
      }
    }
  } catch (const std::exception& e) {
    res.error = std::string("memory");
    std::fprintf(stderr, "adiar: %s\n", e.what());
  }
  res.build_ms = replay::ms(c1, replay::Clock::now());
  if (res.error.empty()) {
    // node counts (plain ROBDD, one BDD per output)
    for (const auto& c : t.counts) {
      const uint64_t n = adiar::bdd_nodecount(val[t.modules[c.m].outputs[c.k]]);
      if (n != c.plain) {
        if (!res.count_mismatch)
          std::fprintf(stderr, "node count mismatch module %u output %u: %llu vs %llu\n", c.m, c.k,
                       (unsigned long long)n, (unsigned long long)c.plain);
        ++res.count_mismatch;
      }
    }
    auto p0 = replay::Clock::now();
    std::vector<std::vector<std::pair<double, double>>> mv(t.modules.size());
    for (size_t m = 0; m < t.modules.size(); ++m) {
      std::vector<std::pair<double, double>> in;
      for (const replay::Input& x : t.modules[m].inputs) in.push_back(x.atom ? t.atoms.at(x.a) : mv.at(x.a).at(x.k));
      for (uint32_t id : t.modules[m].outputs) mv[m].push_back(prob(val[id], in));
    }
    res.prob_ms = replay::ms(p0, replay::Clock::now());
    for (size_t r = 0; r < t.roots.size() && r < t.expect.size(); ++r) {
      const replay::Root& rt = t.roots[r];
      std::pair<double, double> v = rt.kind == replay::Root::Const ? std::make_pair(1.0, 0.0)
                                    : rt.kind == replay::Root::Atom ? t.atoms.at(rt.a)
                                                                    : mv[rt.a][rt.k];
      if (rt.neg) std::swap(v.first, v.second);
      const double P = t.expect[r].first;
      res.max_rel_err = std::max(res.max_rel_err, P == v.first ? 0.0 : std::fabs(v.first - P) / std::max(std::fabs(P), 1e-300));
    }
    res.ok = res.count_mismatch == 0 && res.max_rel_err <= 1e-12;
    if (!res.ok) res.error = "wrong";
  }
  replay::print(res, t);
  val.clear();
  adiar::adiar_deinit();
  return res.ok ? 0 : 1;
}
