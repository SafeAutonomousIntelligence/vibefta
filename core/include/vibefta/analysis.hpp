// fta — analysis orchestration and report.
#pragma once

#include <cmath>
#include <string>
#include <vector>

#include "vibefta/circuit.hpp"
#include "vibefta/instance.hpp"
#include "vibefta/mcs.hpp"
#include "vibefta/model.hpp"

namespace vibefta {

struct AnalysisOptions {
  std::vector<std::string> tops;  // empty: model tops
  bool gates = false;             // values of all gates
  bool importance = false;        // importance measures of every atom (basic event / CCF event)
  bool mcs = false;               // minimal cut sets
  McsOptions mcs_options;
  std::vector<double> curve_times;  // non-empty: unavailability curve (and frequency) at these times
  bool frequency = false;           // failure frequency w(t) at curve times (or mission time)
  bool pfdavg = false;              // average unavailability over [0, mission time]
  bool mttf = false;
  size_t samples = 0;               // > 0: uncertainty analysis with this many samples
  uint64_t seed = 1;
  double mission_time = -1;       // < 0: model's mission time
  CompileOptions compile;
};

struct Report {
  struct Top {
    std::string id;
    double P = 0, Q = 1;
    std::string method = "exact";
    std::string error;  // non-empty: no result (e.g. "budget exceeded")
    struct Imp {
      std::string atom;
      double p, birnbaum, P1, P0;  // P1 = P(S | x failed), P0 = P(S | x working)
      bool recomputed;             // conditional recomputed exactly (cancellation guard)
    };
    std::vector<Imp> importance;
    bool has_mcs = false;
    CutSets mcs;
    std::string mcs_error;
    std::vector<double> curve_t, curve_P, freq;  // curve and frequency (same times)
    std::string freq_method;                     // "exact" | "lower bound"
    double pfdavg = NAN, mttf = NAN, mttf_err = NAN;
    std::string mttf_refused;
    struct Unc {
      size_t n = 0;
      double mean = NAN, sd = NAN, p05 = NAN, p50 = NAN, p95 = NAN;
    } unc;
  };
  std::vector<Top> tops;
  struct GateValue {
    std::string id;
    double P, Q;
  };
  std::vector<GateValue> gates;
  double mission_time = 1;
  std::vector<std::string> atom_names;
  Compiled::Stats stats;
  bool coherent = true;
  struct Timing {
    double instance_ms = 0, compile_ms = 0, evaluate_ms = 0;
    // analysis_ms: the whole computation (model in memory -> all requested results), excluding input
    // parsing (load_ms) and report writing; set by the caller around analyze(). The benchmark uses it.
    double load_ms = NAN, analysis_ms = NAN;
  } timing;
  std::vector<Diagnostic> diagnostics;
};

/// Runs the requested analyses. Input problems are reported as diagnostics in the report;
/// a budget overrun yields a top result with `error` set (never a crash).
Report analyze(const Model& m, const AnalysisOptions& opt);

std::string report_json(const Report& r, const Model& m);
std::string report_text(const Report& r, const Model& m);

}  // namespace vibefta
