// Galileo (.dft) import: static and dynamic gates, lambda / prob basic events.
#include <algorithm>
#include <cctype>
#include <cstdlib>
#include <unordered_map>
#include <unordered_set>

#include "vibefta/io.hpp"

namespace vibefta::io {

namespace {

struct Tok {
  std::string s;
  bool quoted;
};

std::vector<std::vector<Tok>> statements(const std::string& t) {
  std::vector<std::vector<Tok>> out(1);
  size_t i = 0, n = t.size();
  while (i < n) {
    char c = t[i];
    if (std::isspace((unsigned char)c)) { ++i; continue; }
    if (c == '/' && i + 1 < n && t[i + 1] == '/') { while (i < n && t[i] != '\n') ++i; continue; }
    if (c == '/' && i + 1 < n && t[i + 1] == '*') {
      size_t e = t.find("*/", i + 2);
      i = e == std::string::npos ? n : e + 2;
      continue;
    }
    if (c == ';') {
      if (!out.back().empty()) out.emplace_back();
      ++i;
      continue;
    }
    if (c == '"') {
      size_t e = t.find('"', i + 1);
      if (e == std::string::npos) throw Error("Galileo: unterminated string");
      out.back().push_back({t.substr(i + 1, e - i - 1), true});
      i = e + 1;
      continue;
    }
    size_t b = i;
    while (i < n && !std::isspace((unsigned char)t[i]) && t[i] != ';' && t[i] != '"') ++i;
    out.back().push_back({t.substr(b, i - b), false});
  }
  if (out.back().empty()) out.pop_back();
  return out;
}

std::string lower(std::string s) {
  for (auto& c : s) c = (char)std::tolower((unsigned char)c);
  return s;
}

/// Galileo names may contain characters that are not valid ids; map them deterministically.
class Names {
 public:
  std::string map(const std::string& raw) {
    auto it = map_.find(raw);
    if (it != map_.end()) return it->second;
    std::string s;
    for (char c : raw) {
      if (std::isalnum((unsigned char)c) || c == '_' || c == '-' || c == '.') s += c;
      else if (c == '\'') s += "_prime";
      else s += '_';
    }
    if (s.empty() || std::isdigit((unsigned char)s[0])) s = "_" + s;
    std::string base = s;
    for (int k = 2; used_.count(s); ++k) s = base + "_" + std::to_string(k);
    used_.insert(s);
    map_[raw] = s;
    return s;
  }

 private:
  std::unordered_map<std::string, std::string> map_;
  std::unordered_set<std::string> used_;
};

}  // namespace

void read_galileo(const std::string& text, LoadResult& out) {
  Model& m = out.model;
  Names names;
  std::string top;
  std::unordered_set<std::string> warned;
  auto warn_once = [&](const std::string& what) {
    if (warned.insert(what).second)
      out.diagnostics.push_back({Diagnostic::Warning, "W-GALILEO-UNSUPPORTED", "Galileo attribute '" + what + "' is not supported and was ignored", what});
  };
  for (auto& st : statements(text)) {
    if (st.empty()) continue;
    if (!st[0].quoted && lower(st[0].s) == "toplevel") {
      if (st.size() < 2) throw Error("Galileo: 'toplevel' without a name");
      top = names.map(st[1].s);
      continue;
    }
    if (!st[0].quoted && lower(st[0].s) == "param") {
      warn_once("param");
      continue;
    }
    std::string name = names.map(st[0].s);
    if (st.size() >= 2 && !st[1].quoted && st[1].s.find('=') == std::string::npos) {
      std::string kw = lower(st[1].s);
      Gate g;
      g.id = name;
      size_t of = kw.find("of");
      if (kw == "and") g.op = GateOp::And;
      else if (kw == "or") g.op = GateOp::Or;
      else if (kw == "xor") g.op = GateOp::Xor;
      else if (kw == "not") g.op = GateOp::Not;
      else if (kw.rfind("pand", 0) == 0) g.op = GateOp::Pand;
      else if (kw.rfind("por", 0) == 0) g.op = GateOp::Por;
      else if (kw == "wsp" || kw == "csp" || kw == "hsp" || kw == "spare") g.op = GateOp::Spare;
      else if (kw == "fdep" || kw.rfind("pdep", 0) == 0) g.op = GateOp::Fdep;
      else if (kw == "seq") g.op = GateOp::Seq;
      else if (kw == "mutex") g.op = GateOp::Mutex;
      else if (kw.rfind("vot", 0) == 0) {
        g.op = GateOp::AtLeast;
        g.k = std::atoi(kw.c_str() + 3);
      } else if (of != std::string::npos && of > 0 && std::isdigit((unsigned char)kw[0])) {
        g.op = GateOp::AtLeast;
        g.k = std::atoi(kw.substr(0, of).c_str());
      } else {
        throw Error("Galileo: unknown gate type '" + st[1].s + "' for '" + st[0].s + "'");
      }
      for (size_t i = 2; i < st.size(); ++i) g.inputs.push_back(names.map(st[i].s));
      m.gates.push_back(std::move(g));
    } else {
      BasicEvent be;
      be.id = name;
      if (name != st[0].s) be.label = st[0].s;
      std::string lambda, prob, mu;
      for (size_t i = 1; i < st.size(); ++i) {
        const std::string& a = st[i].s;
        size_t eq = a.find('=');
        if (eq == std::string::npos) continue;
        std::string k = lower(a.substr(0, eq)), v = a.substr(eq + 1);
        if (k == "lambda" || k == "rate") lambda = v;
        else if (k == "prob" || k == "probability") prob = v;
        else if (k == "dorm" || k == "dormancy") be.dormancy = std::atof(v.c_str());
        else if (k == "repair" || k == "mu") mu = v;
        else warn_once(k);
      }
      if (!prob.empty()) {
        be.kind = BasicEvent::Kind::Probability;
        be.probability = prob;
      } else if (!lambda.empty()) {
        be.kind = BasicEvent::Kind::Rate;
        be.rate = lambda;
        be.repair_rate = mu;
      }
      m.basic_events.push_back(std::move(be));
    }
  }
  if (top.empty()) throw Error("Galileo: missing 'toplevel'");
  m.tops.push_back(top);
  // A Galileo file describes one system, the 'toplevel' cone: drop elements outside it, so that a
  // converted model has exactly one top event (other tools would analyse every unused gate).
  std::unordered_map<std::string, size_t> gate_of;
  for (size_t g = 0; g < m.gates.size(); ++g) gate_of.emplace(m.gates[g].id, g);
  std::unordered_set<std::string> keep{top};
  std::vector<std::string> stack{top};
  while (!stack.empty()) {
    std::string id = std::move(stack.back());
    stack.pop_back();
    auto it = gate_of.find(id);
    if (it == gate_of.end()) continue;
    for (const auto& in : m.gates[it->second].inputs)
      if (keep.insert(in).second) stack.push_back(in);
  }
  const size_t before = m.gates.size() + m.basic_events.size() + m.house_events.size();
  auto drop = [&](auto& v) {
    v.erase(std::remove_if(v.begin(), v.end(), [&](const auto& e) { return !keep.count(e.id); }), v.end());
  };
  drop(m.gates);
  drop(m.basic_events);
  drop(m.house_events);
  const size_t dropped = before - (m.gates.size() + m.basic_events.size() + m.house_events.size());
  if (dropped)
    out.diagnostics.push_back({Diagnostic::Info, "I-GALILEO-UNREACHABLE",
                               std::to_string(dropped) + " element(s) outside the toplevel '" + top + "' were dropped", ""});
}

}  // namespace vibefta::io
