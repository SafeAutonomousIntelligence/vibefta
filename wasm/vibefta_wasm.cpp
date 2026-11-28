// fta — WebAssembly entry point for the web editor. One C function: model JSON + options JSON
// in, the engine's JSON report (same as `vibefta analyze`, FORMAT.md §8) out. Runs in a Web Worker.
#include <emscripten/emscripten.h>

#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "vibefta/analysis.hpp"
#include "vibefta/io.hpp"
#include "vibefta/model.hpp"
#include "vibefta/version.hpp"
#include "yyjson.h"

using namespace vibefta;

namespace {

std::string g_out;  // returned buffer; valid until the next call

std::string quote(const std::string& s) {
  std::string o = "\"";
  for (char c : s) {
    if (c == '"' || c == '\\') o += '\\', o += c;
    else if ((unsigned char)c < 0x20) {
      char b[8];
      std::snprintf(b, sizeof b, "\\u%04x", c);
      o += b;
    } else o += c;
  }
  return o + "\"";
}

std::string diagnostics_only(const std::vector<Diagnostic>& ds) {
  std::string o = std::string("{\n  \"tool\": \"") + kName + " " + kVersion + "\",\n  \"results\": [],\n  \"diagnostics\": [";
  for (size_t i = 0; i < ds.size(); ++i) {
    const auto& d = ds[i];
    o += (i ? ", " : "") + std::string("{\"severity\": ") +
         quote(d.severity == Diagnostic::Error ? "error" : d.severity == Diagnostic::Warning ? "warning" : "info") +
         ", \"code\": " + quote(d.code) + ", \"message\": " + quote(d.message) + ", \"where\": " + quote(d.where) + "}";
  }
  return o + "]\n}\n";
}

}  // namespace

extern "C" {

EMSCRIPTEN_KEEPALIVE const char* vibefta_version() { return kVersion; }

/// options: {"top": "TOP", "missionTime": 8760, "tasks": ["probability","mcs","importance","gates",
///           "curve","frequency","pfdavg","mttf","uncertainty"], "topK": 100, "cutoff": 0,
///           "curve": [from, to, count], "samples": 10000, "seed": 1, "nodeBudget": 16000000}
EMSCRIPTEN_KEEPALIVE const char* vibefta_analyze(const char* model_json, const char* options_json) {
  try {
    io::LoadResult r = io::load_string(model_json ? model_json : "", io::Format::Json);
    if (r.ok()) validate(r.model, r.diagnostics);
    if (!r.ok()) {
      g_out = diagnostics_only(r.diagnostics);
      return g_out.c_str();
    }
    AnalysisOptions opt;
    std::string curve_spec;
    yyjson_doc* doc = yyjson_read(options_json ? options_json : "{}", options_json ? std::strlen(options_json) : 2, 0);
    yyjson_val* o = doc ? yyjson_doc_get_root(doc) : nullptr;
    if (o && yyjson_is_obj(o)) {
      if (auto* v = yyjson_obj_get(o, "top"); v && yyjson_is_str(v)) opt.tops.push_back(yyjson_get_str(v));
      if (auto* v = yyjson_obj_get(o, "missionTime"); v && yyjson_is_num(v)) opt.mission_time = yyjson_get_num(v);
      if (auto* v = yyjson_obj_get(o, "topK"); v && yyjson_is_num(v)) opt.mcs_options.top_k = (size_t)yyjson_get_num(v);
      if (auto* v = yyjson_obj_get(o, "cutoff"); v && yyjson_is_num(v)) opt.mcs_options.cutoff = yyjson_get_num(v);
      if (auto* v = yyjson_obj_get(o, "samples"); v && yyjson_is_num(v)) opt.samples = (size_t)yyjson_get_num(v);
      if (auto* v = yyjson_obj_get(o, "seed"); v && yyjson_is_num(v)) opt.seed = (uint64_t)yyjson_get_num(v);
      if (auto* v = yyjson_obj_get(o, "nodeBudget"); v && yyjson_is_num(v)) {
        opt.compile.node_budget = (size_t)yyjson_get_num(v);
        opt.mcs_options.node_budget = opt.compile.node_budget;
      }
      bool curve = false;
      if (auto* ts = yyjson_obj_get(o, "tasks"); ts && yyjson_is_arr(ts)) {
        size_t i, n;
        yyjson_val* t;
        yyjson_arr_foreach(ts, i, n, t) {
          if (!yyjson_is_str(t)) continue;
          std::string s = yyjson_get_str(t);
          if (s == "gates") opt.gates = true;
          else if (s == "importance") opt.importance = true;
          else if (s == "mcs") opt.mcs = true;
          else if (s == "curve") curve = true;
          else if (s == "frequency") opt.frequency = true;
          else if (s == "pfdavg") opt.pfdavg = true;
          else if (s == "mttf") opt.mttf = true;
          else if (s == "uncertainty" && opt.samples == 0) opt.samples = 10000;
        }
      }
      double a = 0, b = opt.mission_time > 0 ? opt.mission_time : r.model.mission_time;
      int count = 101;
      if (auto* c = yyjson_obj_get(o, "curve"); c && yyjson_is_arr(c) && yyjson_arr_size(c) == 3) {
        a = yyjson_get_num(yyjson_arr_get(c, 0));
        b = yyjson_get_num(yyjson_arr_get(c, 1));
        count = (int)yyjson_get_num(yyjson_arr_get(c, 2));
        curve = true;
      }
      if (curve && count >= 2)
        for (int k = 0; k < count; ++k) opt.curve_times.push_back(a + (b - a) * k / (count - 1));
    }
    if (doc) yyjson_doc_free(doc);
    opt.compile.threads = 1;
    Report rep = analyze(r.model, opt);
    for (auto& d : r.diagnostics) rep.diagnostics.insert(rep.diagnostics.begin(), d);
    g_out = report_json(rep, r.model);
  } catch (const std::exception& e) {
    g_out = diagnostics_only({Diagnostic{Diagnostic::Error, "internal", e.what(), ""}});
  }
  return g_out.c_str();
}

}  // extern "C"
