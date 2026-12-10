// VibeFTA (command: vibefta) — command line interface.
#include <chrono>
#include <cstdio>
#include <iostream>
#include <map>
#include <string>

#include "CLI11.hpp"
#include "vibefta/analysis.hpp"
#include "vibefta/bdd_engine.hpp"
#include "vibefta/io.hpp"
#include "vibefta/model.hpp"
#include "vibefta/version.hpp"

namespace {

using namespace vibefta;

struct ReorderArgs {
  std::string method = "none";
  size_t at = CompileOptions{}.reorder_at;
  size_t final_at = 0;
  double work = CompileOptions{}.reorder_work;
} g_reorder;

struct EngineArgs {
  std::string name = "own";
  unsigned threads = 1;
  std::string record_trace;  // docs/BDD_TRACES.md
} g_engine;

void print_diagnostics(const std::vector<Diagnostic>& ds, const std::string& file) {
  for (auto& d : ds) {
    const char* sev = d.severity == Diagnostic::Error ? "error" : d.severity == Diagnostic::Warning ? "warning" : "info";
    std::fprintf(stderr, "%s: %s [%s] %s%s%s\n", file.c_str(), sev, d.code.c_str(), d.message.c_str(),
                 d.where.empty() ? "" : "  (at ", d.where.empty() ? "" : (d.where + ")").c_str());
  }
}

io::LoadResult load(const std::string& path, bool validate_model) {
  io::LoadResult r = io::load_file(path);
  if (r.ok() && validate_model) validate(r.model, r.diagnostics);
  return r;
}

int cmd_validate(const std::string& path) {
  auto r = load(path, true);
  print_diagnostics(r.diagnostics, path);
  size_t errors = 0, warnings = 0;
  for (auto& d : r.diagnostics) (d.severity == Diagnostic::Error ? errors : warnings) += 1;
  std::printf("%s: %s (%zu error(s), %zu warning(s))\n", path.c_str(), errors ? "INVALID" : "valid", errors, warnings);
  return errors ? 1 : 0;
}

int cmd_info(const std::string& path) {
  auto r = load(path, true);
  print_diagnostics(r.diagnostics, path);
  if (!r.ok()) return 1;
  const Model& m = r.model;
  std::map<std::string, size_t> ops;
  size_t anonymous = 0;
  for (auto& g : m.gates) {
    ops[to_string(g.op)]++;
    anonymous += g.anonymous;
  }
  size_t q[3] = {0, 0, 0};
  for (auto& b : m.basic_events) q[(int)b.kind]++;
  std::printf("model        %s\n", m.name.empty() ? "(unnamed)" : m.name.c_str());
  std::printf("top events   ");
  for (auto& t : m.top_events()) std::printf("%s ", t.c_str());
  std::printf("\nbasic events %zu (probability %zu, rate %zu, unquantified %zu)\n", m.basic_events.size(), q[1], q[2], q[0]);
  std::printf("house events %zu\nparameters   %zu\nCCF groups   %zu\n", m.house_events.size(), m.parameters.size(), m.ccf_groups.size());
  std::printf("gates        %zu (%zu inline)\n", m.gates.size(), anonymous);
  for (auto& [k, v] : ops) std::printf("  %-10s %zu\n", k.c_str(), v);
  std::printf("mission time %g %s%s\n", m.mission_time, m.time_unit.c_str(), m.mission_time_set ? "" : " (default)");
  return 0;
}

int cmd_convert(const std::string& in, const std::string& out) {
  auto r = load(in, false);
  print_diagnostics(r.diagnostics, in);
  if (!r.ok()) return 1;
  io::Format f = io::detect_format(out, "{");
  std::string text = f == io::Format::OpenPsa ? io::write_open_psa(r.model) : io::write_json(r.model);
  if (out == "-") std::fwrite(text.data(), 1, text.size(), stdout);
  else io::write_file(out, text);
  return 0;
}

int cmd_analyze(const std::string& path, const std::vector<std::string>& tasks, const std::vector<std::string>& tops,
                double mission, const std::string& format, const std::string& out, const std::string& var_order,
                const std::vector<std::string>& portfolio, const std::vector<std::string>& disabled, size_t budget, size_t top_k, double cutoff, unsigned threads,
                const std::string& curve_arg, size_t samples_arg, uint64_t seed, const std::string& race_policy) {
  using clk = std::chrono::steady_clock;
  const auto t_load = clk::now();
  auto r = load(path, true);
  const double load_ms = std::chrono::duration<double, std::milli>(clk::now() - t_load).count();
  bool has_error = !r.ok();
  if (has_error) {
    print_diagnostics(r.diagnostics, path);
    return 1;
  }
  AnalysisOptions opt;
  opt.tops = tops;
  opt.mission_time = mission;
  opt.compile.node_budget = budget;
  opt.compile.threads = threads;
  opt.compile.reorder = g_reorder.method == "sift"            ? CompileOptions::Reorder::Sift
                        : g_reorder.method == "sift-converge" ? CompileOptions::Reorder::SiftConverge
                                                              : CompileOptions::Reorder::None;
  opt.compile.reorder_at = g_reorder.at;
  opt.compile.reorder_final_at = g_reorder.final_at;
  opt.compile.reorder_work = g_reorder.work;
  if (g_engine.name != "own" && opt.compile.reorder != CompileOptions::Reorder::None) {
    std::fprintf(stderr, "vibefta: --reorder is available only with --bdd-engine own\n");
    return 2;
  }
  opt.compile.bdd_engine = g_engine.name;
  opt.compile.bdd_engine_threads = g_engine.threads;
  opt.compile.record_trace = g_engine.record_trace;
  if (!g_engine.record_trace.empty() && opt.compile.reorder != CompileOptions::Reorder::None) {
    std::fprintf(stderr, "vibefta: --record-trace needs a static order (no --reorder)\n");
    return 2;
  }
  opt.mcs_options.top_k = top_k;
  opt.mcs_options.cutoff = cutoff;
  std::string curve_spec = curve_arg;
  size_t samples = samples_arg;
  for (auto& t : tasks) {
    if (t == "gates") opt.gates = true;
    else if (t == "importance") opt.importance = true;
    else if (t == "mcs") opt.mcs = true;
    else if (t == "curve") {
      if (curve_spec.empty()) curve_spec = "0:" + std::to_string(mission > 0 ? mission : 1.0) + ":101";
    } else if (t == "frequency") opt.frequency = true;
    else if (t == "pfdavg") opt.pfdavg = true;
    else if (t == "mttf") opt.mttf = true;
    else if (t == "uncertainty") {
      if (samples == 0) samples = 10000;
    }
    else if (t != "probability") {
      std::fprintf(stderr, "vibefta: unknown task '%s'\n", t.c_str());
      return 2;
    }
  }
  if (!curve_spec.empty()) {
    double a = 0, b = 0;
    int n = 0;
    if (std::sscanf(curve_spec.c_str(), "%lf:%lf:%d", &a, &b, &n) != 3 || n < 2) {
      std::fprintf(stderr, "vibefta: --curve expects from:to:count, e.g. 0:8760:101\n");
      return 2;
    }
    for (int k = 0; k < n; ++k) opt.curve_times.push_back(a + (b - a) * k / (n - 1));
  }
  opt.samples = samples;
  opt.seed = seed;
  if (!race_policy.empty()) apply_race_policy(race_policy, opt.compile);  // throws Error for unknown names
  if (!portfolio.empty()) {
    opt.compile.pdag.portfolio.clear();
    for (auto& name : portfolio) {
      PdagOptions::Order o{};
      PdagOptions::parse_order(name, o);  // names checked by the option parser
      opt.compile.pdag.portfolio.push_back(o);
    }
    opt.compile.pdag.order = opt.compile.pdag.portfolio[0];
  }
  if (var_order != "auto") {
    opt.compile.pdag.auto_order = false;
    PdagOptions::parse_order(var_order, opt.compile.pdag.order);
  }
  for (auto& d : disabled) {
    if (d == "coalesce" || d == "P4") opt.compile.pdag.coalesce = false;
    else if (d == "modules" || d == "P5") opt.compile.pdag.modules = false;
    else if (d == "optimize" || d == "P9") opt.compile.pdag.optimize = false;
    else if (d == "new-modules" || d == "P6") opt.compile.pdag.new_modules = false;
    else if (d == "merge-common" || d == "P7") opt.compile.pdag.merge_common = false;
    else if (d == "distributivity" || d == "P8") opt.compile.pdag.distributivity = false;
  }
  const auto t_analysis = clk::now();
  Report rep = analyze(r.model, opt);
  rep.timing.analysis_ms = std::chrono::duration<double, std::milli>(clk::now() - t_analysis).count();
  rep.timing.load_ms = load_ms;
  for (auto& d : r.diagnostics) rep.diagnostics.insert(rep.diagnostics.begin(), d);
  std::string text = format == "text" ? report_text(rep, r.model) : report_json(rep, r.model);
  if (out.empty() || out == "-") std::fwrite(text.data(), 1, text.size(), stdout);
  else io::write_file(out, text);
  for (auto& d : rep.diagnostics)
    if (d.severity == Diagnostic::Error) {
      print_diagnostics({d}, path);
      return 1;
    }
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  CLI::App app{"VibeFTA (command: vibefta) — fast fault tree analysis"};
  app.set_version_flag("--version", std::string(vibefta::kName) + " " + vibefta::kVersion);
  app.require_subcommand(1);

  std::string file, out;
  auto* v = app.add_subcommand("validate", "check a model and report problems");
  v->add_option("model", file, "model file (.json, Open-PSA .xml, Galileo .dft)")->required();
  auto* i = app.add_subcommand("info", "print model statistics");
  i->add_option("model", file)->required();
  auto* c = app.add_subcommand("convert", "convert between formats (output format from extension: .json, .xml)");
  c->add_option("input", file)->required();
  c->add_option("output", out, "output file or - for stdout")->required();

  auto* a = app.add_subcommand("analyze", "analyse a model");
  std::vector<std::string> tasks{"probability"}, tops, disabled;
  double mission = -1;
  std::string format = "json", var_order = "auto";
  size_t budget = 50'000'000;
  a->add_option("model", file, "model file")->required();
  a->add_option("--task", tasks, "probability,gates,importance,mcs,curve,frequency,pfdavg,mttf,uncertainty")->delimiter(',');
  a->add_option("--top", tops, "top event(s) (default: the model's)")->delimiter(',');
  a->add_option("--mission", mission, "mission time (default: the model's)");
  a->add_option("--format", format, "json | text")->check(CLI::IsMember({"json", "text"}));
  a->add_option("-o,--output", out, "output file (default: stdout)");
  std::vector<std::string> order_names, portfolio;
  for (auto o : PdagOptions::all_orders()) order_names.emplace_back(PdagOptions::order_name(o));
  std::string order_help;
  for (auto& nm : order_names) order_help += " | " + nm;
  a->add_option("--var-order", var_order, "auto" + order_help)->check(CLI::IsMember([&] {
    auto v = order_names;
    v.insert(v.begin(), "auto");
    return v;
  }()));
  std::string race_policy;
  a->add_option("--race-policy", race_policy,
                "race of --var-order auto: u (default: the heuristic race, docs/DESIGN.md) | other policies are "
                "experimental (core/include/vibefta/circuit.hpp); the environment variable FTA_RACE_POLICY overrides it");
  a->add_option("--portfolio", portfolio,
                "orders raced by --var-order auto, in this order (default rsloan-span,dfs,sloan,dfs-shared-first,force,force-span, "
                "that is H6, H1, H5, H2, H3, H4)")
      ->delimiter(',')
      ->check(CLI::IsMember(order_names));
  a->add_option("--disable", disabled, "steps to switch off: coalesce or P4 (S1, S5: coalescing), optimize or P9 (S2: Boolean optimization), "
                "merge-common or P7 (S3: merging common arguments), distributivity or P8 (S4: distributivity, absorption), "
                "new-modules or P6 (S6: new modules), modules or P5 (Step 3: find modules)")->delimiter(',');
  a->add_option("--node-budget", budget, "maximum number of live BDD nodes");
  a->add_option("--reorder", g_reorder.method, "dynamic variable reordering: none | sift | sift-converge (default none)")
      ->check(CLI::IsMember({"none", "sift", "sift-converge"}));
  a->add_option("--reorder-at", g_reorder.at, "sift when a module's BDD reaches this many live nodes (0 = never during the build)");
  a->add_option("--reorder-final", g_reorder.final_at,
                "sift a module's final BDD before freezing when it has at least this many nodes (0 = never)");
  a->add_option("--reorder-work", g_reorder.work, "sifting work budget per call, in node visits per live node");
  a->add_option("--bdd-engine", g_engine.name,
                "BDD package for the module builds (docs/ENGINES.md); this build: " + [] {
                  std::string s;
                  for (auto& n : bdd_engine_names()) s += (s.empty() ? "" : " | ") + n;
                  return s;
                }())
      ->check(CLI::IsMember(bdd_engine_names()));
  a->add_option("--bdd-engine-threads", g_engine.threads,
                "worker threads of the BDD library (sylvan, oxidd; default 1 = sequential)");
  a->add_option("--record-trace", g_engine.record_trace,
                "write the BDD operation trace of the final module builds to this file (docs/BDD_TRACES.md)");
  unsigned threads = 1;
  std::string curve;
  size_t samples = 0;
  uint64_t seed = 1;
  a->add_option("--curve", curve, "time points from:to:count (tasks curve, frequency)");
  a->add_option("--samples", samples, "uncertainty samples (task uncertainty, default 10000)");
  a->add_option("--seed", seed, "random seed for uncertainty analysis");
  a->add_option("--threads", threads, "threads for module compilation (results are identical for any value)");
  size_t top_k = 100;
  double cutoff = 0;
  a->add_option("--top-k", top_k, "number of most probable cut sets to list (default 100)");
  a->add_option("--cutoff", cutoff, "list only cut sets with probability >= cutoff");

  CLI11_PARSE(app, argc, argv);
  try {
    if (*v) return cmd_validate(file);
    if (*i) return cmd_info(file);
    if (*c) return cmd_convert(file, out);
    if (*a) return cmd_analyze(file, tasks, tops, mission, format, out, var_order, portfolio, disabled, budget, top_k, cutoff, threads, curve, samples, seed, race_policy);
  } catch (const std::exception& e) {
    std::fprintf(stderr, "vibefta: error: %s\n", e.what());
    return 2;
  }
  return 0;
}
