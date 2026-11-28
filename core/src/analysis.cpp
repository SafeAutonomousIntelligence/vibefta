#include "vibefta/analysis.hpp"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <algorithm>
#include <memory>
#include <sstream>

#include "vibefta/bdd.hpp"
#include "vibefta/io.hpp"
#include "vibefta/quantities.hpp"
#include "vibefta/version.hpp"

namespace vibefta {

namespace {
double ms_since(std::chrono::steady_clock::time_point t0) {
  return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}
std::string num(double v) {
  if (std::isnan(v)) return "null";
  if (std::isinf(v)) return v > 0 ? "\"inf\"" : "\"-inf\"";
  return io::fmt_number(v);
}
std::string q(const std::string& s) {
  std::string o = "\"";
  for (char c : s) {
    if (c == '"' || c == '\\') o += '\\';
    o += c;
  }
  return o + "\"";
}
}  // namespace

Report analyze(const Model& m, const AnalysisOptions& opt) {
  Report rep;
  rep.mission_time = opt.mission_time >= 0 ? opt.mission_time : m.mission_time;
  std::vector<std::string> tops = opt.tops.empty() ? m.top_events() : opt.tops;
  if (tops.empty()) {
    rep.diagnostics.push_back({Diagnostic::Error, "E-NO-TOP", "the model has no top event", ""});
    return rep;
  }
  for (auto& t : tops) {
    const ElemRef* r = m.find(t);
    if (!r || (r->kind != ElemKind::Gate && r->kind != ElemKind::Basic && r->kind != ElemKind::House)) {
      rep.diagnostics.push_back({Diagnostic::Error, "E-UNDEFINED", "top event '" + t + "' is not defined", t});
      return rep;
    }
  }
  auto t0 = std::chrono::steady_clock::now();
  Instance in = Instance::build(m);
  rep.timing.instance_ms = ms_since(t0);
  for (auto& a : in.atoms()) rep.atom_names.push_back(a.name);

  CompileOptions copt = opt.compile;
  if (opt.gates)
    for (auto& g : m.gates)
      if (!g.anonymous) copt.pdag.observable.push_back(g.id);

  t0 = std::chrono::steady_clock::now();
  Compiled c;
  try {
    c = compile(m, in, tops, copt);
  } catch (const BudgetExceeded& e) {
    rep.timing.compile_ms = ms_since(t0);
    for (auto& t : tops) rep.tops.push_back({t, NAN, NAN, "none", "budget exceeded: " + std::string(e.what())});
    return rep;
  }
  rep.timing.compile_ms = ms_since(t0);
  rep.stats = c.stats;
  rep.coherent = c.coherent;

  // every atom used by the compiled circuits needs a probability
  std::vector<uint8_t> used(in.atoms().size(), 0);
  for (auto& mod : c.modules)
    for (auto& r : mod.inputs)
      if (r.kind == ValueRef::Atom) used[r.index] = 1;
  for (auto& r : c.roots)
    if (r.kind == ValueRef::Atom) used[r.index] = 1;
  for (size_t a = 0; a < in.atoms().size(); ++a)
    if (used[a] && in.atoms()[a].pq_reg == UINT32_MAX) {
      rep.diagnostics.push_back({Diagnostic::Error, "E-UNQUANTIFIED",
                                 "basic event '" + in.atoms()[a].name + "' has no probability or rate", in.atoms()[a].name});
    }
  for (auto& d : rep.diagnostics)
    if (d.severity == Diagnostic::Error) return rep;

  t0 = std::chrono::steady_clock::now();
  std::vector<double> p, qv;
  double time = rep.mission_time;
  in.eval_atoms(&time, 1, expr::Mode::Point, 0, 0, p, qv);
  for (size_t a = 0; a < in.atoms().size(); ++a)
    if (used[a] && !(p[a] >= 0 && p[a] <= 1)) {
      rep.diagnostics.push_back({Diagnostic::Error, "E-PROBABILITY-RANGE",
                                 "probability of '" + in.atoms()[a].name + "' is " + num(p[a]) + " (must be in [0, 1])",
                                 in.atoms()[a].name});
    }
  for (auto& d : rep.diagnostics)
    if (d.severity == Diagnostic::Error) return rep;
  Values v = evaluate(c, p, qv, 1);
  rep.timing.evaluate_ms = ms_since(t0);
  for (size_t r = 0; r < tops.size(); ++r) rep.tops.push_back({tops[r], v.rootP[r], v.rootQ[r], "exact", "", {}});
  if (!copt.record_trace.empty()) {
    // BDD operation trace (docs/BDD_TRACES.md): compile() wrote the operations; append the atom
    // probabilities and the reference values of the roots
    std::FILE* f = std::fopen(copt.record_trace.c_str(), "a");
    if (!f) throw Error("cannot append to trace file " + copt.record_trace);
    for (size_t a = 0; a < in.atoms().size(); ++a)
      if (used[a]) std::fprintf(f, "atom %zu %.17g %.17g\n", a, p[a], qv[a]);
    for (size_t r = 0; r < tops.size(); ++r) std::fprintf(f, "expect %zu %.17g %.17g\n", r, v.rootP[r], v.rootQ[r]);
    std::fprintf(f, "end-trace\n");
    std::fclose(f);
  }
  if (opt.mcs) {
    for (size_t r = 0; r < tops.size(); ++r) {
      rep.tops[r].has_mcs = true;
      try {
        rep.tops[r].mcs = minimal_cut_sets(c, r, p, opt.mcs_options);
      } catch (const BudgetExceeded& e) {
        rep.tops[r].mcs_error = std::string("budget exceeded: ") + e.what();
      }
    }
  }
  // ---- time-dependent and statistical quantities (lane sweeps on the same compiled circuits)
  bool repairable = false, prob_ccf = false;
  for (size_t a = 0; a < in.atoms().size(); ++a) {
    if (!used[a]) continue;
    repairable |= in.atoms()[a].repair_reg != UINT32_MAX;
    prob_ccf |= in.atoms()[a].ccf_group >= 0 && in.atoms()[a].rate_reg == UINT32_MAX;
  }
  std::vector<double> times = opt.curve_times;
  if (times.empty() && (opt.frequency || opt.pfdavg)) {
    const int n = opt.pfdavg ? 1001 : 1;
    for (int k = 0; k < n; ++k) times.push_back(n == 1 ? time : time * k / (n - 1));
  }
  std::unique_ptr<Instance> sample_in;
  if (opt.samples > 0) sample_in = std::make_unique<Instance>(Instance::build(m, expr::Mode::Sample));
  for (size_t r = 0; r < tops.size(); ++r) {
    auto& t = rep.tops[r];
    if (!times.empty() && (!opt.curve_times.empty() || opt.pfdavg)) {
      Curve cv = curve(c, in, r, times);
      t.curve_t = cv.t;
      t.curve_P = cv.P;
      if (opt.pfdavg && times.front() == 0) {
        double area = 0;
        for (size_t k = 1; k < times.size(); ++k) area += 0.5 * (cv.P[k] + cv.P[k - 1]) * (times[k] - times[k - 1]);
        t.pfdavg = area / (times.back() - times.front());
      }
    }
    if (opt.frequency) {
      if (t.curve_t.empty()) t.curve_t = times;
      t.freq = frequency(c, in, r, t.curve_t, !c.coherent);
      t.freq_method = c.coherent ? "exact" : "lower bound (non-coherent)";
    }
    if (opt.mttf) {
      if (!c.coherent) t.mttf_refused = "the tree may be non-coherent";
      else if (repairable) t.mttf_refused = "the model contains repairable events";
      else if (prob_ccf) t.mttf_refused = "a CCF group uses probability scaling (use 'rate' for time-dependent CCF)";
      else t.mttf = mttf(c, in, r, &t.mttf_err);
    }
    if (sample_in) {
      std::vector<double> xs = uncertainty_samples(c, *sample_in, r, time, opt.samples, opt.seed);
      double mean = 0;
      for (double x : xs) mean += x;
      mean /= xs.size();
      double var = 0;
      for (double x : xs) var += (x - mean) * (x - mean);
      std::sort(xs.begin(), xs.end());
      auto quant = [&](double f) { return xs[std::min(xs.size() - 1, (size_t)std::floor(f * (xs.size() - 1) + 0.5))]; };
      t.unc = {xs.size(), mean, xs.size() > 1 ? std::sqrt(var / (xs.size() - 1)) : 0, quant(0.05), quant(0.5), quant(0.95)};
    }
  }
  if (opt.importance) {
    const double kGuard = 1.0 - 1.0 / 1024;
    for (size_t r = 0; r < tops.size(); ++r) {
      Adjoints adj = adjoints(c, p, qv, r);
      const double P = adj.P;
      auto& imp = rep.tops[r].importance;
      std::vector<std::pair<size_t, int>> flagged;  // (index in imp, value to fix: 1 -> P1, 0 -> P0)
      for (size_t a = 0; a < in.atoms().size(); ++a) {
        if (!used[a]) continue;
        double B = adj.T1[a] - adj.T0[a];
        Report::Top::Imp x{in.atoms()[a].name, p[a], B, P + qv[a] * B, P - p[a] * B, false};
        if (p[a] * B > kGuard * P) flagged.push_back({imp.size(), 0});        // P0 would cancel
        else if (-qv[a] * B > kGuard * P) flagged.push_back({imp.size(), 1}); // P1 would cancel
        imp.push_back(x);
      }
      // exact recomputation of the cancelling conditionals, one lane per flagged atom
      const int W = lanes_for(c, 64);
      for (size_t f0 = 0; f0 < flagged.size(); f0 += W) {
        int w = (int)std::min<size_t>(W, flagged.size() - f0);
        std::vector<double> pl(p.size() * w), ql(p.size() * w);
        for (size_t a = 0; a < p.size(); ++a)
          for (int l = 0; l < w; ++l) {
            pl[a * w + l] = p[a];
            ql[a * w + l] = qv[a];
          }
        std::vector<size_t> atom_of(w);
        for (int l = 0; l < w; ++l) {
          auto [ii, which] = flagged[f0 + l];
          size_t a = 0;
          while (in.atoms()[a].name != imp[ii].atom) ++a;
          atom_of[l] = a;
          pl[a * w + l] = which ? 1.0 : 0.0;
          ql[a * w + l] = which ? 0.0 : 1.0;
        }
        Values vv = evaluate(c, pl, ql, w);
        for (int l = 0; l < w; ++l) {
          auto [ii, which] = flagged[f0 + l];
          (which ? imp[ii].P1 : imp[ii].P0) = vv.rootP[r * w + l];
          imp[ii].recomputed = true;
        }
      }
      // CCF members (DESIGN §3): condition on "member failed" A = OR of its atoms a_1..a_k.
      //   P0 = P(S | all a_i = 0);  P(S and A) = sum_i P(S | a_<i = 0, a_i = 1) * p_i * prod_<i (1 - p_j)
      // Every term is an exact lane evaluation, so nothing cancels.
      struct Lane {
        size_t member;  // index into imp
        int i;          // -1: all atoms 0 (P0); else first failed atom
      };
      std::vector<Lane> lanes;
      std::vector<std::vector<uint32_t>> member_atoms;
      std::vector<double> PA;
      const auto& ea = in.event_atoms();
      for (size_t b = 0; b < ea.size(); ++b) {
        if (ea[b].size() < 2) continue;
        bool any = false;
        for (uint32_t a : ea[b]) any |= (bool)used[a];
        if (!any) continue;
        double none = 1, pa = 0;  // P(A) as a sum of non-negative terms
        for (uint32_t a : ea[b]) {
          pa += p[a] * none;
          none *= qv[a];
        }
        size_t mi = imp.size();
        imp.push_back({m.basic_events[b].id, pa, 0, 0, 0, true});
        member_atoms.push_back(ea[b]);
        PA.push_back(pa);
        lanes.push_back({mi, -1});
        for (int i = 0; i < (int)ea[b].size(); ++i) lanes.push_back({mi, i});
      }
      const size_t first_member = imp.size() - member_atoms.size();
      std::vector<double> PSA(member_atoms.size(), 0.0);
      for (size_t f0 = 0; f0 < lanes.size(); f0 += W) {
        int w = (int)std::min<size_t>(W, lanes.size() - f0);
        std::vector<double> pl(p.size() * w), ql(p.size() * w);
        for (size_t a = 0; a < p.size(); ++a)
          for (int l = 0; l < w; ++l) {
            pl[a * w + l] = p[a];
            ql[a * w + l] = qv[a];
          }
        for (int l = 0; l < w; ++l) {
          const Lane& ln = lanes[f0 + l];
          const auto& atoms = member_atoms[ln.member - first_member];
          const int upto = ln.i < 0 ? (int)atoms.size() : ln.i;
          for (int j = 0; j < upto; ++j) {
            pl[atoms[j] * w + l] = 0.0;
            ql[atoms[j] * w + l] = 1.0;
          }
          if (ln.i >= 0) {
            pl[atoms[ln.i] * w + l] = 1.0;
            ql[atoms[ln.i] * w + l] = 0.0;
          }
        }
        Values vv = evaluate(c, pl, ql, w);
        for (int l = 0; l < w; ++l) {
          const Lane& ln = lanes[f0 + l];
          const size_t k = ln.member - first_member;
          const double val = vv.rootP[r * w + l];
          if (ln.i < 0) {
            imp[ln.member].P0 = val;
          } else {
            const auto& atoms = member_atoms[k];
            double weight = p[atoms[ln.i]];
            for (int j = 0; j < ln.i; ++j) weight *= qv[atoms[j]];
            PSA[k] += val * weight;
          }
        }
      }
      for (size_t k = 0; k < member_atoms.size(); ++k) {
        auto& x = imp[first_member + k];
        x.P1 = PA[k] > 0 ? PSA[k] / PA[k] : x.P0;
        x.birnbaum = x.P1 - x.P0;
      }
    }
  }
  if (opt.gates)
    for (size_t g = 0; g < m.gates.size(); ++g)
      if (!m.gates[g].anonymous && c.gate_known[g]) rep.gates.push_back({m.gates[g].id, v.gateP[g], v.gateQ[g]});
  return rep;
}

std::string report_json(const Report& r, const Model& m) {
  std::ostringstream os;
  os << "{\n  \"tool\": " << q(std::string(kName) + " " + kVersion) << ",\n";
  if (!m.name.empty()) os << "  \"model\": " << q(m.name) << ",\n";
  os << "  \"missionTime\": " << num(r.mission_time) << ",\n";
  os << "  \"coherent\": " << (r.coherent ? "true" : "false") << ",\n";
  os << "  \"results\": [";
  for (size_t i = 0; i < r.tops.size(); ++i) {
    const auto& t = r.tops[i];
    os << (i ? ",\n    " : "\n    ") << "{\"top\": " << q(t.id);
    if (t.error.empty())
      os << ", \"probability\": {\"value\": " << num(t.P) << ", \"complement\": " << num(t.Q) << ", \"method\": " << q(t.method) << "}";
    else
      os << ", \"error\": " << q(t.error);
    if (t.has_mcs) {
      os << ",\n     \"cutSets\": {";
      if (!t.mcs_error.empty()) {
        os << "\"error\": " << q(t.mcs_error);
      } else {
        const auto& cs = t.mcs;
        os << "\"count\": " << q(to_decimal(cs.count)) << ", \"rareEvent\": " << num(cs.rare_event)
           << ", \"zbddNodes\": " << cs.zbdd_nodes << ", \"byOrder\": [";
        for (size_t k = 0; k < cs.by_order.size(); ++k) os << (k ? ", " : "") << num(cs.by_order[k]);
        os << "], \"top\": [";
        for (size_t k = 0; k < cs.top.size(); ++k) {
          os << (k ? ",\n        " : "\n        ") << "{\"p\": " << num(cs.top[k].p) << ", \"events\": [";
          for (size_t j = 0; j < cs.top[k].atoms.size(); ++j) os << (j ? ", " : "") << q(r.atom_names[cs.top[k].atoms[j]]);
          os << "]}";
        }
        os << "]";
      }
      os << "}";
    }
    if (!t.curve_t.empty()) {
      auto arr = [&](const std::vector<double>& v) {
        std::string a = "[";
        for (size_t k = 0; k < v.size(); ++k) a += (k ? ", " : "") + num(v[k]);
        return a + "]";
      };
      os << ",\n     \"curve\": {\"t\": " << arr(t.curve_t);
      if (!t.curve_P.empty()) os << ", \"unavailability\": " << arr(t.curve_P);
      if (!t.freq.empty()) os << ", \"frequency\": " << arr(t.freq) << ", \"frequencyMethod\": " << q(t.freq_method);
      os << "}";
    }
    if (!std::isnan(t.pfdavg)) os << ",\n     \"pfdavg\": " << num(t.pfdavg);
    if (!t.mttf_refused.empty()) os << ",\n     \"mttf\": {\"value\": null, \"reason\": " << q(t.mttf_refused) << "}";
    else if (!std::isnan(t.mttf))
      os << ",\n     \"mttf\": {\"value\": " << num(t.mttf) << ", \"quadratureError\": " << num(t.mttf_err) << "}";
    if (t.unc.n)
      os << ",\n     \"uncertainty\": {\"samples\": " << t.unc.n << ", \"mean\": " << num(t.unc.mean) << ", \"sd\": " << num(t.unc.sd)
         << ", \"p05\": " << num(t.unc.p05) << ", \"median\": " << num(t.unc.p50) << ", \"p95\": " << num(t.unc.p95) << "}";
    if (!t.importance.empty()) {
      os << ",\n     \"importance\": {";
      for (size_t k = 0; k < t.importance.size(); ++k) {
        const auto& x = t.importance[k];
        double P = t.P;
        auto ratio = [](double a, double b) { return b > 0 ? a / b : (a > 0 ? INFINITY : NAN); };
        os << (k ? ",\n       " : "\n       ") << q(x.atom) << ": {\"p\": " << num(x.p) << ", \"birnbaum\": " << num(x.birnbaum)
           << ", \"criticality\": " << num(ratio(x.p * x.birnbaum, P)) << ", \"fv\": " << num(ratio(x.p * x.birnbaum, P))
           << ", \"dif\": " << num(ratio(x.p * x.P1, P)) << ", \"raw\": " << num(ratio(x.P1, P))
           << ", \"rrw\": " << num(ratio(P, x.P0)) << ", \"P1\": " << num(x.P1) << ", \"P0\": " << num(x.P0) << "}";
      }
      os << "}";
    }
    os << "}";
  }
  os << "\n  ]";
  if (!r.gates.empty()) {
    os << ",\n  \"gates\": {";
    for (size_t i = 0; i < r.gates.size(); ++i)
      os << (i ? ",\n    " : "\n    ") << q(r.gates[i].id) << ": " << num(r.gates[i].P);
    os << "\n  }";
  }
  os << ",\n  \"stats\": {\"pdagGatesInput\": " << r.stats.pdag_gates_input << ", \"pdagGates\": " << r.stats.pdag_gates
     << ", \"pdagVars\": " << r.stats.pdag_vars << ", \"modules\": " << r.stats.modules
     << ", \"bddPeakNodes\": " << r.stats.bdd_peak_nodes << ", \"circuitNodes\": " << r.stats.circuit_nodes;
  if (r.stats.reorderings)
    os << ", \"reorderings\": " << r.stats.reorderings << ", \"reorderSwaps\": " << r.stats.reorder_swaps;
  if (r.stats.bdd_created)
    os << ", \"bddNodesCreated\": " << r.stats.bdd_created << ", \"raceNodesCreated\": " << r.stats.race_created
       << ", \"cacheLookups\": " << r.stats.cache_lookups;
  if (r.stats.fallback_builds) os << ", \"fallbackBuilds\": " << r.stats.fallback_builds;
  os << ", \"p9Rewrites\": " << r.stats.p9_rewrites << ", \"p9Work\": " << r.stats.p9_work << ", \"p9Size\": " << r.stats.p9_size;
  os << ", \"p7Merges\": " << r.stats.p7_merges << ", \"p8Rewrites\": " << r.stats.p8_rewrites;
  os << ", \"bddEngine\": " << q(r.stats.engine);
  if (!r.stats.engine_version.empty()) os << ", \"bddEngineVersion\": " << q(r.stats.engine_version);
  os << "}";
  os << ",\n  \"timingMs\": {\"instance\": " << num(r.timing.instance_ms) << ", \"compile\": " << num(r.timing.compile_ms)
     << ", \"evaluate\": " << num(r.timing.evaluate_ms);
  os << ", \"preprocess\": " << num(r.stats.pdag_ms);  // part of compile
  // module BDD builds (part of compile): all modules incl. the order race; freeze is part of bdd
  os << ", \"bdd\": " << num(r.stats.bdd_ms) << ", \"freeze\": " << num(r.stats.freeze_ms);
  {
    // per module (modules taking at least 1 ms): build time incl. race and freeze, chosen order
    os << ", \"bddModules\": [";
    bool first = true;
    for (size_t i = 0; i < r.stats.module_ms.size(); ++i) {
      if (r.stats.module_ms[i] < 1.0) continue;
      os << (first ? "" : ", ") << "{\"module\": " << i << ", \"ms\": " << num(r.stats.module_ms[i])
         << ", \"order\": " << r.stats.module_order[i] << "}";
      first = false;
    }
    os << "]";
  }
  // Finer split of compile (diagnostics): compile = retry + preprocess + (orderSelection - orders) +
  // bddBuild + small rest. preprocess (PDAG of the used attempt) includes the global orders (orders);
  // orderSelection = all order computation + discarded order-race attempts (race); bddBuild = the
  // module builds whose result is used; retry = failed preprocessing-portfolio attempts (whole
  // attempts); discarded = race + retry.
  os << ", \"orders\": " << num(r.stats.order_ms) << ", \"orderSelection\": " << num(r.stats.order_ms + r.stats.race_ms)
     << ", \"bddBuild\": " << num(r.stats.build_ms) << ", \"race\": " << num(r.stats.race_ms)
     << ", \"retry\": " << num(r.stats.retry_ms) << ", \"discarded\": " << num(r.stats.race_ms + r.stats.retry_ms);
  if (r.stats.engine != "own") {
    // overhead split of an external engine (docs/ENGINES.md); calls only in timing builds
    if (r.stats.engine_call_ms >= 0)
      os << ", \"engineCalls\": " << num(r.stats.engine_call_ms) << ", \"raceCalls\": " << num(r.stats.race_call_ms)
         << ", \"retryCalls\": " << num(r.stats.retry_call_ms) << ", \"engineReset\": " << num(r.stats.engine_reset_ms);
  }
  if (!std::isnan(r.timing.load_ms)) os << ", \"load\": " << num(r.timing.load_ms);
  if (!std::isnan(r.timing.analysis_ms)) os << ", \"analysis\": " << num(r.timing.analysis_ms);
  os << "}";
  os << ",\n  \"diagnostics\": [";
  for (size_t i = 0; i < r.diagnostics.size(); ++i) {
    const auto& d = r.diagnostics[i];
    os << (i ? ", " : "") << "{\"severity\": " << q(d.severity == Diagnostic::Error ? "error" : d.severity == Diagnostic::Warning ? "warning" : "info")
       << ", \"code\": " << q(d.code) << ", \"message\": " << q(d.message) << "}";
  }
  os << "]\n}\n";
  return os.str();
}

std::string report_text(const Report& r, const Model& m) {
  std::ostringstream os;
  char buf[256];
  for (auto& t : r.tops) {
    if (t.error.empty())
      std::snprintf(buf, sizeof buf, "%-24s P = %.10g   (%s, mission time %g)\n", t.id.c_str(), t.P, t.method.c_str(), r.mission_time);
    else
      std::snprintf(buf, sizeof buf, "%-24s no result: %s\n", t.id.c_str(), t.error.c_str());
    os << buf;
  }
  // per-top details (only what was requested); the JSON report carries the full data
  for (auto& t : r.tops) {
    if (!t.error.empty()) continue;
    const bool details = t.has_mcs || !t.curve_t.empty() || !std::isnan(t.pfdavg) || !std::isnan(t.mttf) ||
                         !t.mttf_refused.empty() || t.unc.n || !t.importance.empty();
    if (!details) continue;
    os << "\n" << t.id << ":\n";
    if (t.has_mcs) {
      if (!t.mcs_error.empty()) {
        os << "  cut sets: " << t.mcs_error << "\n";
      } else {
        const auto& cs = t.mcs;
        os << "  minimal cut sets: " << to_decimal(cs.count);
        std::snprintf(buf, sizeof buf, ", rare-event sum %.6g\n", cs.rare_event);
        os << buf;
        for (size_t k = 0; k < cs.top.size(); ++k) {
          std::snprintf(buf, sizeof buf, "    %.4e  ", cs.top[k].p);
          os << buf;
          for (size_t j = 0; j < cs.top[k].atoms.size(); ++j) os << (j ? " * " : "") << r.atom_names[cs.top[k].atoms[j]];
          os << "\n";
        }
      }
    }
    if (!t.curve_t.empty()) {
      os << "  " << (t.freq.empty() ? "t, unavailability" : "t, unavailability, frequency") << ":\n";
      const size_t n = t.curve_t.size(), step = n > 11 ? (n - 1) / 10 : 1;
      for (size_t k = 0; k < n; k += step) {
        size_t i = (k + step >= n) ? n - 1 : k;  // always show the last point
        double P = t.curve_P.empty() ? NAN : t.curve_P[i];
        if (t.freq.empty())
          std::snprintf(buf, sizeof buf, "    %-12g %.6e\n", t.curve_t[i], P);
        else
          std::snprintf(buf, sizeof buf, "    %-12g %.6e  %.6e\n", t.curve_t[i], P, t.freq[i]);
        os << buf;
        if (i == n - 1) break;
      }
    }
    if (!std::isnan(t.pfdavg)) {
      std::snprintf(buf, sizeof buf, "  PFDavg %.6e\n", t.pfdavg);
      os << buf;
    }
    if (!t.mttf_refused.empty()) os << "  MTTF: " << t.mttf_refused << "\n";
    else if (!std::isnan(t.mttf)) {
      std::snprintf(buf, sizeof buf, "  MTTF %.8g\n", t.mttf);
      os << buf;
    }
    if (t.unc.n) {
      std::snprintf(buf, sizeof buf, "  uncertainty (%zu samples): mean %.4e, sd %.4e, 5%% %.4e, median %.4e, 95%% %.4e\n",
                    (size_t)t.unc.n, t.unc.mean, t.unc.sd, t.unc.p05, t.unc.p50, t.unc.p95);
      os << buf;
    }
    if (!t.importance.empty()) {
      std::vector<size_t> idx(t.importance.size());
      for (size_t k = 0; k < idx.size(); ++k) idx[k] = k;
      auto fv = [&](size_t k) { return t.P > 0 ? t.importance[k].p * t.importance[k].birnbaum / t.P : 0.0; };
      std::stable_sort(idx.begin(), idx.end(), [&](size_t a, size_t b) { return fv(a) > fv(b); });
      const size_t shown = std::min<size_t>(idx.size(), 20);
      os << "  importance (" << shown << " of " << idx.size() << " events, by Fussell-Vesely):\n";
      std::snprintf(buf, sizeof buf, "    %-24s %-12s %-12s %-12s %-12s\n", "event", "Birnbaum", "FV", "RAW", "RRW");
      os << buf;
      for (size_t j = 0; j < shown; ++j) {
        const auto& x = t.importance[idx[j]];
        double raw = t.P > 0 ? x.P1 / t.P : NAN, rrw = x.P0 > 0 ? t.P / x.P0 : INFINITY;
        std::snprintf(buf, sizeof buf, "    %-24s %-12.5g %-12.5g %-12.5g %-12.5g\n", x.atom.c_str(), x.birnbaum, fv(idx[j]),
                      raw, rrw);
        os << buf;
      }
    }
  }
  if (!r.gates.empty()) {
    os << "\ngates:\n";
    for (auto& g : r.gates) {
      std::snprintf(buf, sizeof buf, "  %-30s %.10g\n", g.id.c_str(), g.P);
      os << buf;
    }
  }
  std::snprintf(buf, sizeof buf, "\nPDAG %zu -> %zu gates, %zu vars, %zu modules; BDD peak %zu nodes, circuit %zu nodes\n",
                r.stats.pdag_gates_input, r.stats.pdag_gates, r.stats.pdag_vars, r.stats.modules, r.stats.bdd_peak_nodes,
                r.stats.circuit_nodes);
  os << buf;
  std::snprintf(buf, sizeof buf, "time: instance %.3f ms, compile %.3f ms (preprocess %.3f ms), evaluate %.3f ms\n",
                r.timing.instance_ms, r.timing.compile_ms, r.stats.pdag_ms, r.timing.evaluate_ms);
  os << buf;
  (void)m;
  return os.str();
}

}  // namespace vibefta
