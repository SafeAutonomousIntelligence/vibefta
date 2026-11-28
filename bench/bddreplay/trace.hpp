// Fault-tree BDD trace replay (docs/BDD_TRACES.md): parsing, verification and reporting shared by
// the C/C++ replay drivers. Nothing here is timed: each driver executes the operations itself in
// its library's native API (no shared virtual interface); this header only reads the trace into
// memory beforehand and checks the result afterwards.
#pragma once

#include <sys/resource.h>

#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

namespace replay {

enum Op : uint8_t { VAR, CONST, NOT, AND, OR, XOR, ITE, FREE };

struct Ins {
  Op op;
  uint32_t r, a, b, c;  // result id; operands (VAR: a = level; CONST: a = value; FREE: a = id)
};

struct Input {
  bool atom;       // true: atom `a`; false: output `k` of module `a`
  uint32_t a, k;
};

struct Module {
  std::vector<Input> inputs;      // by level
  std::vector<uint32_t> outputs;  // ids
};

struct Root {
  enum Kind { Const, Atom, Mod } kind;
  uint32_t a = 0, k = 0;
  bool neg = false;
};

struct Trace {
  uint32_t nvars = 0, nids = 0;
  std::vector<Ins> ops;
  std::vector<Module> modules;
  std::vector<Root> roots;
  struct Count {
    uint32_t m, k;
    uint64_t ce, plain;
  };
  std::vector<Count> counts;
  std::unordered_map<uint32_t, std::pair<double, double>> atoms;  // atom -> (p, q)
  std::vector<std::pair<double, double>> expect;                  // root -> (P, Q)
  size_t n_apply = 0;                                             // and/or/xor/ite/not operations
};

[[noreturn]] inline void die(const std::string& msg) {
  std::fprintf(stderr, "replay: %s\n", msg.c_str());
  std::exit(3);
}

/// Reads a trace (plain text, or gzip via `gzip -dc` when the name ends in .gz).
inline Trace load(const std::string& path) {
  std::FILE* f = nullptr;
  const bool gz = path.size() > 3 && path.compare(path.size() - 3, 3, ".gz") == 0;
  if (gz) f = popen(("gzip -dc '" + path + "'").c_str(), "r");
  else f = std::fopen(path.c_str(), "r");
  if (!f) die("cannot open " + path);
  Trace t;
  char line[4096], w[64], name[4000];
  bool header = false, complete = false;
  Module* cur = nullptr;
  while (std::fgets(line, sizeof line, f)) {
    if (!header) {
      if (std::strncmp(line, "vibefta-bdd-trace 1", 19) != 0) die("not a vibefta-bdd-trace 1 file: " + path);
      header = true;
      continue;
    }
    if (line[0] == '#' || line[0] == '\n') continue;
    unsigned r = 0, a = 0, b = 0, c = 0;
    if (std::sscanf(line, "%63s", w) != 1) continue;
    const std::string op = w;
    auto ins = [&](Op o, int n) {
      int got = std::sscanf(line, "%*s %u %u %u %u", &r, &a, &b, &c);
      if (got != n) die("bad line: " + std::string(line));
      if (r != t.nids) die("ids must be dense and increasing: " + std::string(line));
      t.nids = r + 1;
      t.ops.push_back({o, r, a, b, c});
    };
    if (op == "and") ins(AND, 3), ++t.n_apply;
    else if (op == "or") ins(OR, 3), ++t.n_apply;
    else if (op == "free") {
      if (std::sscanf(line, "%*s %u", &a) != 1) die("bad line: " + std::string(line));
      t.ops.push_back({FREE, 0, a, 0, 0});
    } else if (op == "const") ins(CONST, 2);
    else if (op == "var") ins(VAR, 2);
    else if (op == "not") ins(NOT, 2), ++t.n_apply;
    else if (op == "ite") ins(ITE, 4), ++t.n_apply;
    else if (op == "xor") ins(XOR, 3), ++t.n_apply;
    else if (op == "vars") std::sscanf(line, "%*s %u", &t.nvars);
    else if (op == "modules") continue;
    else if (op == "module") {
      t.modules.emplace_back();
      cur = &t.modules.back();
    } else if (op == "input") {
      unsigned lvl;
      if (std::sscanf(line, "%*s %u %63s %u %u", &lvl, w, &a, &b) < 3) die("bad line: " + std::string(line));
      if (!cur || lvl != cur->inputs.size()) die("inputs must be listed by level");
      cur->inputs.push_back({std::strcmp(w, "atom") == 0, a, std::strcmp(w, "atom") == 0 ? 0u : b});
    } else if (op == "output") {
      if (std::sscanf(line, "%*s %u %u", &a, &b) != 2 || !cur) die("bad line: " + std::string(line));
      cur->outputs.push_back(b);
    } else if (op == "end") cur = nullptr;
    else if (op == "root") {
      Root rt;
      int neg = 0;
      unsigned idx;
      if (std::sscanf(line, "%*s %u %63s", &idx, w) != 2) die("bad line: " + std::string(line));
      if (!std::strcmp(w, "const")) {
        std::sscanf(line, "%*s %*u %*s %u", &a);
        rt.kind = Root::Const;
        rt.neg = a == 0;
      } else if (!std::strcmp(w, "atom")) {
        std::sscanf(line, "%*s %*u %*s %u %d", &a, &neg);
        rt.kind = Root::Atom;
        rt.a = a;
        rt.neg = neg;
      } else {
        std::sscanf(line, "%*s %*u %*s %u %u %d", &a, &b, &neg);
        rt.kind = Root::Mod;
        rt.a = a;
        rt.k = b;
        rt.neg = neg;
      }
      t.roots.push_back(rt);
    } else if (op == "nodes") {
      unsigned long long ce, pl;
      if (std::sscanf(line, "%*s %u %u %llu %llu", &a, &b, &ce, &pl) != 4) die("bad line: " + std::string(line));
      t.counts.push_back({a, b, ce, pl});
    } else if (op == "atom") {
      double p, q;
      if (std::sscanf(line, "%*s %u %lf %lf", &a, &p, &q) != 3) die("bad line: " + std::string(line));
      t.atoms[a] = {p, q};
    } else if (op == "expect") {
      double p, q;
      if (std::sscanf(line, "%*s %u %lf %lf", &a, &p, &q) != 3) die("bad line: " + std::string(line));
      t.expect.push_back({p, q});
    } else if (op == "end-trace") complete = true;
    else die("unknown line: " + std::string(line));
    (void)name;
  }
  if (gz) pclose(f);
  else std::fclose(f);
  if (!complete) die("incomplete trace (no end-trace): " + path);
  return t;
}

using Clock = std::chrono::steady_clock;
inline double ms(Clock::time_point a, Clock::time_point b) {
  return std::chrono::duration<double, std::milli>(b - a).count();
}

/// Probability of every module output and of the roots, by a memoised traversal of the library's
/// node graph. G provides (all for library handles H):
///   bool terminal(H) -> is a constant;  bool value(H) -> its value (terminal only)
///   uint64_t key(H) -> identity of the regular node;  bool complemented(H)
///   uint32_t level(H);  H high(H), low(H) -> children of the *regular* node (with their own tags)
/// (P, Q) are propagated without subtraction exactly as VibeFTA's evaluate(): P = p*Ph + q*Pl.
template <class G, class H>
struct Prob {
  G& g;
  const std::vector<std::pair<double, double>>& in;
  std::unordered_map<uint64_t, std::pair<double, double>> memo;
  std::pair<double, double> operator()(H h) {
    std::pair<double, double> r;
    if (g.terminal(h)) return g.value(h) ? std::make_pair(1.0, 0.0) : std::make_pair(0.0, 1.0);
    const uint64_t k = g.key(h);
    auto it = memo.find(k);
    if (it != memo.end()) {
      r = it->second;
    } else {
      auto [ph, qh] = (*this)(g.high(h));
      auto [pl, ql] = (*this)(g.low(h));
      const auto [px, qx] = in[g.level(h)];
      r = {px * ph + qx * pl, px * qh + qx * ql};
      memo.emplace(k, r);
    }
    if (g.complemented(h)) std::swap(r.first, r.second);
    return r;
  }
};

/// Number of distinct inner nodes reachable from h (by node identity, i.e. regular nodes).
template <class G, class H>
uint64_t count_nodes(G& g, H h) {
  std::unordered_set<uint64_t> seen;
  std::vector<H> st{h};
  while (!st.empty()) {
    H x = st.back();
    st.pop_back();
    if (g.terminal(x) || !seen.insert(g.key(x)).second) continue;
    st.push_back(g.high(x));
    st.push_back(g.low(x));
  }
  return seen.size();
}

struct Result {
  std::string lib, config;
  double init_ms = 0, build_ms = 0, prob_ms = 0;
  bool ok = false;
  std::string error;
  uint64_t peak_nodes = 0;  // library's own count, 0 = not available
  double max_rel_err = 0;
  int count_mismatch = 0;
  std::string extra;  // additional JSON fields (",\"k\": v")
};

inline double peak_rss_mb() {
  struct rusage ru;
  getrusage(RUSAGE_SELF, &ru);
  return ru.ru_maxrss / 1024.0;  // Linux: kilobytes
}

/// Verifies node counts (complement-edge or plain reference) and the root probabilities; prints
/// one JSON line. `outs[m][k]` are the library handles of the module outputs.
template <class G, class H>
void verify_and_report(const Trace& t, G& g, const std::vector<std::vector<H>>& outs, bool complement_edges,
                       Result& res) {
  // node counts
  for (const auto& c : t.counts) {
    uint64_t n = count_nodes<G, H>(g, outs[c.m][c.k]);
    if (n != (complement_edges ? c.ce : c.plain)) {
      if (!res.count_mismatch)
        std::fprintf(stderr, "node count mismatch module %u output %u: %llu vs reference %llu\n", c.m, c.k,
                     (unsigned long long)n, (unsigned long long)(complement_edges ? c.ce : c.plain));
      ++res.count_mismatch;
    }
  }
  // probabilities (timed separately)
  auto t0 = Clock::now();
  std::vector<std::vector<std::pair<double, double>>> val(t.modules.size());
  for (size_t m = 0; m < t.modules.size(); ++m) {
    std::vector<std::pair<double, double>> in;
    for (const Input& x : t.modules[m].inputs) {
      if (x.atom) {
        auto it = t.atoms.find(x.a);
        if (it == t.atoms.end()) die("no probability for atom " + std::to_string(x.a));
        in.push_back(it->second);
      } else {
        in.push_back(val.at(x.a).at(x.k));
      }
    }
    Prob<G, H> pr{g, in, {}};
    for (H h : outs[m]) val[m].push_back(pr(h));
  }
  res.prob_ms = ms(t0, Clock::now());
  for (size_t r = 0; r < t.roots.size() && r < t.expect.size(); ++r) {
    const Root& rt = t.roots[r];
    std::pair<double, double> v;
    if (rt.kind == Root::Const) v = {1.0, 0.0};
    else if (rt.kind == Root::Atom) v = t.atoms.at(rt.a);
    else v = val[rt.a][rt.k];
    if (rt.neg) std::swap(v.first, v.second);
    const double P = t.expect[r].first;
    const double err = P == v.first ? 0.0 : std::fabs(v.first - P) / std::max(std::fabs(P), 1e-300);
    res.max_rel_err = std::max(res.max_rel_err, err);
  }
  res.ok = res.count_mismatch == 0 && res.max_rel_err <= 1e-12;
  if (!res.ok && res.error.empty()) res.error = "wrong";
}

inline void print(const Result& r, const Trace& t) {
  std::printf(
      "{\"lib\": \"%s\", \"config\": \"%s\", \"status\": \"%s\", \"init_ms\": %.6f, \"build_ms\": %.6f, "
      "\"prob_ms\": %.6f, \"ops\": %zu, \"apply_ops\": %zu, \"peak_nodes\": %llu, \"max_rel_err\": %.3g, "
      "\"count_mismatch\": %d, \"rss_mb\": %.1f%s}\n",
      r.lib.c_str(), r.config.c_str(), r.ok ? "ok" : (r.error.empty() ? "wrong" : r.error.c_str()), r.init_ms,
      r.build_ms, r.prob_ms, t.ops.size(), t.n_apply, (unsigned long long)r.peak_nodes, r.max_rel_err,
      r.count_mismatch, peak_rss_mb(), r.extra.c_str());
  std::fflush(stdout);
}

/// Command line: <driver> <trace> [key=value ...]; returns the value of `key` or `def`.
struct Args {
  std::string trace;
  std::unordered_map<std::string, std::string> kv;
  Args(int argc, char** argv) {
    if (argc < 2) die("usage: <driver> <trace[.gz]> [config=defaults|equal|tuned] [key=value ...]");
    trace = argv[1];
    for (int i = 2; i < argc; ++i) {
      const char* e = std::strchr(argv[i], '=');
      if (!e) die(std::string("expected key=value: ") + argv[i]);
      kv[std::string(argv[i], (size_t)(e - argv[i]))] = e + 1;
    }
  }
  std::string str(const std::string& k, const std::string& def) const {
    auto it = kv.find(k);
    return it == kv.end() ? def : it->second;
  }
  double num(const std::string& k, double def) const {
    auto it = kv.find(k);
    return it == kv.end() ? def : std::atof(it->second.c_str());
  }
};

/// Equal-memory budget in bytes (config=equal; default 2048 MiB, as `-M` of bdd-benchmark).
inline size_t memory_bytes(const Args& a) { return (size_t)a.num("mem_mb", 2048) << 20; }

}  // namespace replay
