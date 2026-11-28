// Open-PSA Model Exchange Format (XML) import / export.
#include <algorithm>
#include <cctype>
#include <cstring>
#include <functional>
#include <sstream>
#include <unordered_map>
#include <unordered_set>

#include "vibefta/expr.hpp"
#include "vibefta/io.hpp"
#include "pugixml.hpp"

namespace vibefta::io {

namespace {

constexpr int kMaxDepth = 256;

std::string attr(const pugi::xml_node& n, const char* a) { return n.attribute(a).as_string(); }
std::string label_of(const pugi::xml_node& n) {
  auto l = n.child("label");
  std::string s = l ? std::string(l.text().as_string()) : std::string();
  // collapse whitespace
  std::string o;
  bool sp = false;
  for (char c : s) {
    if (std::isspace((unsigned char)c)) sp = !o.empty();
    else {
      if (sp) o += ' ';
      o += c;
      sp = false;
    }
  }
  return o;
}
bool is_meta(const char* name) { return !std::strcmp(name, "label") || !std::strcmp(name, "attributes"); }
pugi::xml_node first_expr(const pugi::xml_node& e) {
  for (auto c : e.children())
    if (c.type() == pugi::node_element && !is_meta(c.name())) return c;
  return {};
}
std::string name_ref(const std::string& name) {
  bool plain = !name.empty() && (std::isalpha((unsigned char)name[0]) || name[0] == '_') && name != "t" && name != "time";
  for (char c : name) plain &= std::isalnum((unsigned char)c) || c == '_';
  return plain ? name : "`" + name + "`";
}

class OpsaReader {
 public:
  explicit OpsaReader(LoadResult& out) : out_(out), m_(out.model) {}

  void read(const pugi::xml_node& root) {
    if (root.attribute("name")) m_.name = attr(root, "name");
    for (auto c : root.children()) {
      std::string n = c.name();
      if (n == "define-fault-tree" || n == "define-component") container(c, 0);
      else if (n == "model-data") container(c, 0);
      else if (n.rfind("define-", 0) == 0 && (n == "define-parameter" || n == "define-basic-event" ||
                                              n == "define-house-event" || n == "define-gate" || n == "define-CCF-group"))
        element(c);
      else if (n == "define-event-tree" || n == "define-initiating-event" || n == "define-rule" ||
               n == "define-alignment" || n == "define-consequence" || n == "define-substitution") {
        if (!warned_et_) warn("W-OPSA-UNSUPPORTED", "event-tree constructs (" + n + ", ...) are not supported yet and were skipped", n);
        warned_et_ = true;
      }
    }
    finish();
  }

 private:
  void warn(const char* code, const std::string& msg, const std::string& where) {
    out_.diagnostics.push_back({Diagnostic::Warning, code, msg, where});
  }
  void error(const char* code, const std::string& msg, const std::string& where) {
    out_.diagnostics.push_back({Diagnostic::Error, code, msg, where});
  }

  void container(const pugi::xml_node& c, int depth) {
    if (depth > kMaxDepth) throw Error("Open-PSA components nested too deeply");
    for (auto e : c.children()) {
      std::string n = e.name();
      if (n == "define-component") container(e, depth + 1);
      else element(e);
    }
  }

  void element(const pugi::xml_node& e) {
    std::string n = e.name();
    if (n == "define-gate") {
      Gate g;
      g.id = attr(e, "name");
      g.label = label_of(e);
      pugi::xml_node f = first_expr(e);
      size_t idx = m_.gates.size();
      m_.gates.push_back(g);
      if (!f) {
        error("E-OPSA", "gate '" + g.id + "' has no formula", g.id);
        return;
      }
      formula(idx, f, 0);
    } else if (n == "define-basic-event") {
      BasicEvent be;
      be.id = attr(e, "name");
      be.label = label_of(e);
      pugi::xml_node x = first_expr(e);
      if (x) quantify(be, x);
      defined_be_.insert(be.id);
      m_.basic_events.push_back(std::move(be));
    } else if (n == "define-house-event") {
      HouseEvent h;
      h.id = attr(e, "name");
      h.label = label_of(e);
      auto c = e.child("constant");
      h.state = c && std::string(c.attribute("value").as_string()) == "true";
      m_.house_events.push_back(std::move(h));
    } else if (n == "define-parameter") {
      Parameter p;
      p.id = attr(e, "name");
      p.unit = attr(e, "unit");
      p.label = label_of(e);
      pugi::xml_node x = first_expr(e);
      if (!x) {
        error("E-OPSA", "parameter '" + p.id + "' has no expression", p.id);
        return;
      }
      std::string s = expression(x, 0);
      // a parameter that is one deviate -> value (mean) + uncertainty
      std::string xn = x.name();
      if (xn.size() > 8 && xn.compare(xn.size() - 8, 8, "-deviate") == 0) {
        p.uncertainty = s;
        p.value = s;  // point value = mean of the deviate (evaluated by the engine)
      } else {
        p.value = s;
      }
      m_.parameters.push_back(std::move(p));
    } else if (n == "define-CCF-group") {
      CcfGroup g;
      g.id = attr(e, "name");
      g.label = label_of(e);
      std::string model = attr(e, "model");
      if (!parse_ccf_model(model, &g.model)) error("E-OPSA", "CCF group '" + g.id + "': unknown model '" + model + "'", g.id);
      for (auto b : e.child("members").children())
        if (b.type() == pugi::node_element) g.members.push_back(attr(b, "name"));
      if (auto d = e.child("distribution")) {
        pugi::xml_node x = first_expr(d);
        if (x) {
          std::string xn = x.name();
          if (xn == "exponential" && is_mission_time_pair(x)) {
            g.rate = expression(x.first_child(), 0);
          } else {
            g.probability = expression(x, 0);
          }
        }
      }
      std::vector<std::pair<int, std::string>> fs;
      auto add = [&](const pugi::xml_node& f) {
        pugi::xml_node x = first_expr(f);
        if (x) fs.push_back({f.attribute("level").as_int(0), expression(x, 0)});
      };
      if (auto f = e.child("factor")) add(f);
      for (auto f : e.child("factors").children("factor")) add(f);
      std::stable_sort(fs.begin(), fs.end(), [](auto& a, auto& b) { return a.first < b.first; });
      for (auto& [l, x] : fs) g.factors.push_back(x);
      m_.ccf_groups.push_back(std::move(g));
    }
  }

  static bool is_mission_time_pair(const pugi::xml_node& x) {
    int n = 0;
    pugi::xml_node second;
    for (auto c : x.children())
      if (c.type() == pugi::node_element) {
        if (n == 1) second = c;
        ++n;
      }
    return n == 2 && std::string(second.name()) == "system-mission-time";
  }

  void quantify(BasicEvent& be, const pugi::xml_node& x) {
    std::string xn = x.name();
    if (xn == "exponential" && is_mission_time_pair(x)) {
      be.kind = BasicEvent::Kind::Rate;
      be.rate = expression(x.first_child(), 0);
      return;
    }
    be.kind = BasicEvent::Kind::Probability;
    be.probability = expression(x, 0);
  }

  void formula(size_t idx, const pugi::xml_node& f, int depth) {
    if (depth > kMaxDepth) throw Error("Open-PSA formula nested too deeply in gate '" + m_.gates[idx].id + "'");
    std::string n = f.name();
    GateOp op;
    if (n == "atleast") {
      m_.gates[idx].op = GateOp::AtLeast;
      m_.gates[idx].k = f.attribute("min").as_int();
    } else if (n == "gate" || n == "basic-event" || n == "house-event" || n == "event" || n == "constant") {
      m_.gates[idx].op = GateOp::Null;
      m_.gates[idx].inputs = {leaf(f)};
      return;
    } else if (n == "cardinality") {
      // cardinality(min, max) = atleast(min) and not atleast(max+1)
      int lo = f.attribute("min").as_int(), hi = f.attribute("max").as_int();
      std::vector<std::string> args = arguments(idx, f, depth);
      std::string base = m_.gates[idx].id;
      Gate a{base + "#lo", "", GateOp::AtLeast, lo, args, true};
      Gate b{base + "#hi", "", GateOp::AtLeast, hi + 1, args, true};
      Gate nb{base + "#not_hi", "", GateOp::Not, 0, {b.id}, true};
      m_.gates[idx].op = GateOp::And;
      m_.gates[idx].inputs = {a.id, nb.id};
      m_.gates.push_back(a);
      m_.gates.push_back(b);
      m_.gates.push_back(nb);
      return;
    } else if (parse_gate_op(n, &op)) {
      m_.gates[idx].op = op;
    } else {
      error("E-OPSA", "unsupported formula <" + n + "> in gate '" + m_.gates[idx].id + "'", m_.gates[idx].id);
      return;
    }
    m_.gates[idx].inputs = arguments(idx, f, depth);
  }

  std::vector<std::string> arguments(size_t idx, const pugi::xml_node& f, int depth) {
    std::vector<std::string> args;
    int nested = 0;
    for (auto c : f.children()) {
      if (c.type() != pugi::node_element) continue;
      std::string cn = c.name();
      if (cn == "gate" || cn == "basic-event" || cn == "house-event" || cn == "event" || cn == "constant") {
        args.push_back(leaf(c));
      } else {
        Gate g;
        g.id = m_.gates[idx].id + "#" + std::to_string(++nested);
        g.anonymous = true;
        size_t j = m_.gates.size();
        m_.gates.push_back(g);
        formula(j, c, depth + 1);
        args.push_back(m_.gates[j].id);
      }
    }
    return args;
  }

  std::string leaf(const pugi::xml_node& c) {
    if (std::string(c.name()) == "constant") {
      bool v = std::string(c.attribute("value").as_string()) == "true";
      std::string id = v ? "TRUE" : "FALSE";
      if (!(v ? have_true_ : have_false_)) {
        m_.house_events.push_back({id, "", v});
        (v ? have_true_ : have_false_) = true;
      }
      return id;
    }
    return attr(c, "name");
  }

  /// Top-level expression: a lone parameter reference is stored as the plain name.
  std::string expression(const pugi::xml_node& x, int depth) {
    std::string s = expression_rec(x, depth);
    if (s.size() > 2 && s.front() == '`' && s.back() == '`' && s.find('`', 1) == s.size() - 1) return s.substr(1, s.size() - 2);
    return s;
  }

  std::string expression_rec(const pugi::xml_node& x, int depth) {
    if (depth > kMaxDepth) throw Error("Open-PSA expression nested too deeply");
    std::string n = x.name();
    auto args = [&]() {
      std::vector<std::string> a;
      for (auto c : x.children())
        if (c.type() == pugi::node_element) a.push_back(expression_rec(c, depth + 1));
      return a;
    };
    auto join = [&](const std::vector<std::string>& a, const char* op) {
      std::string s = "(";
      for (size_t i = 0; i < a.size(); ++i) s += (i ? op : "") + a[i];
      return s + ")";
    };
    auto call = [&](const char* fn, const std::vector<std::string>& a, std::vector<const char*> names = {}) {
      std::string s = std::string(fn) + "(";
      for (size_t i = 0; i < a.size(); ++i) {
        if (i) s += ", ";
        if (i < names.size()) s += std::string(names[i]) + "=";
        s += a[i];
      }
      return s + ")";
    };
    if (n == "float" || n == "int") return fmt_number(x.attribute("value").as_double());
    if (n == "bool") return std::string(x.attribute("value").as_string()) == "true" ? "1" : "0";
    if (n == "parameter" || n == "variable") return name_ref(attr(x, "name"));
    if (n == "system-mission-time") return "t";
    if (n == "pi") return "3.141592653589793";
    if (n == "neg") return "(-" + args()[0] + ")";
    if (n == "add") return join(args(), " + ");
    if (n == "sub") return join(args(), " - ");
    if (n == "mul") return join(args(), " * ");
    if (n == "div") return join(args(), " / ");
    if (n == "exp" || n == "log" || n == "log10" || n == "sqrt" || n == "abs" || n == "min" || n == "max" || n == "pow")
      return call(n.c_str(), args());
    if (n == "exponential") {
      auto a = args();
      if (a.size() == 2) return call("exponential", a, {"rate", "t"});
      if (a.size() == 4) return call("glm", a, {"gamma", "rate", "repair", "t"});
    }
    if (n == "GLM") return call("glm", args(), {"gamma", "rate", "repair", "t"});
    if (n == "Weibull") return call("weibull", args(), {"scale", "shape", "t0", "t"});
    if (n == "periodic-test") {
      auto a = args();
      if (a.size() == 4) return call("periodic_test", {a[0], a[1], a[2], a[3]}, {"rate", "interval", "first", "t"});
      warn("W-OPSA-PERIODIC", "periodic-test with " + std::to_string(a.size()) + " arguments simplified to the 4-argument form", "");
      if (a.size() >= 4) return call("periodic_test", {a[0], a[a.size() - 3], a[a.size() - 2], a.back()}, {"rate", "interval", "first", "t"});
    }
    if (n == "uniform-deviate") return call("uniform", args(), {"min", "max"});
    if (n == "normal-deviate") return call("normal", args(), {"mean", "sd"});
    if (n == "lognormal-deviate") {
      auto a = args();
      if (a.size() == 2) return call("lognormal", a, {"mu", "sigma"});
      return call("lognormal", a, {"mean", "ef", "level"});
    }
    if (n == "gamma-deviate") return call("gamma", args(), {"k", "theta"});
    if (n == "beta-deviate") return call("beta", args(), {"a", "b"});
    if (n == "mean") {
      auto a = args();
      return "(" + join(a, " + ") + " / " + std::to_string(a.size()) + ")";
    }
    throw Error("unsupported Open-PSA expression <" + n + ">");
  }

  void finish() {
    // CCF members may be declared only inside the group
    for (auto& g : m_.ccf_groups)
      for (auto& mem : g.members)
        if (!defined_be_.count(mem)) {
          BasicEvent be;
          be.id = mem;
          defined_be_.insert(mem);
          m_.basic_events.push_back(be);
        } else {
          for (auto& be : m_.basic_events)
            if (be.id == mem) be.kind = BasicEvent::Kind::Unquantified;
        }
  }

  LoadResult& out_;
  Model& m_;
  bool have_true_ = false, have_false_ = false, warned_et_ = false;
  std::unordered_set<std::string> defined_be_;
};

std::string xml_escape(const std::string& s) {
  std::string o;
  for (char c : s) {
    switch (c) {
      case '<': o += "&lt;"; break;
      case '>': o += "&gt;"; break;
      case '&': o += "&amp;"; break;
      case '"': o += "&quot;"; break;
      default: o += c;
    }
  }
  return o;
}

void expr_xml(const expr::Ast& a, int n, std::ostringstream& os) {
  using expr::Op;
  const auto& nd = a.nodes[n];
  auto kids = [&](const char* tag) {
    os << "<" << tag << ">";
    for (int c : nd.args) expr_xml(a, c, os);
    os << "</" << tag << ">";
  };
  switch (nd.op) {
    case Op::Const: os << "<float value=\"" << fmt_number(nd.value) << "\"/>"; return;
    case Op::Time: os << "<system-mission-time/>"; return;
    case Op::Param: os << "<parameter name=\"" << xml_escape(nd.name) << "\"/>"; return;
    case Op::Neg: kids("neg"); return;
    case Op::Add: kids("add"); return;
    case Op::Sub: kids("sub"); return;
    case Op::Mul: kids("mul"); return;
    case Op::Div: kids("div"); return;
    case Op::Pow: kids("pow"); return;
    case Op::Exp: kids("exp"); return;
    case Op::Log: kids("log"); return;
    case Op::Log10: kids("log10"); return;
    case Op::Sqrt: kids("sqrt"); return;
    case Op::Abs: kids("abs"); return;
    case Op::Min: kids("min"); return;
    case Op::Max: kids("max"); return;
    case Op::Exponential: kids("exponential"); return;
    case Op::Glm: kids("GLM"); return;
    case Op::Weibull: kids("Weibull"); return;
    case Op::PeriodicTest: kids("periodic-test"); return;
    case Op::Normal: kids("normal-deviate"); return;
    case Op::Uniform: kids("uniform-deviate"); return;
    case Op::Lognormal: kids("lognormal-deviate"); return;
    case Op::LognormalMuSigma: kids("lognormal-deviate"); return;
    case Op::Gamma: kids("gamma-deviate"); return;
    case Op::Beta: kids("beta-deviate"); return;
    default: throw Error("expression cannot be exported to Open-PSA");
  }
}

thread_local const Model* g_model_for_export = nullptr;  // set while write_open_psa runs (single-threaded export)

void expr_xml(const std::string& src, std::ostringstream& os) {
  if (g_model_for_export) {
    const ElemRef* r = g_model_for_export->find(src);
    if (r && r->kind == ElemKind::Param) {
      os << "<parameter name=\"" << xml_escape(src) << "\"/>";
      return;
    }
  }
  char* end = nullptr;
  double v = std::strtod(src.c_str(), &end);
  if (end != src.c_str() && *end == 0) {
    os << "<float value=\"" << fmt_number(v) << "\"/>";
    return;
  }
  expr::Ast a = expr::parse(src);
  expr_xml(a, a.root, os);
}

}  // namespace

void read_open_psa(const std::string& text, LoadResult& out) {
  if (text.find("<!DOCTYPE") != std::string::npos) throw Error("XML with a DOCTYPE is not accepted");
  pugi::xml_document doc;
  auto res = doc.load_buffer(text.data(), text.size());
  if (!res) throw Error(std::string("XML error: ") + res.description() + " at byte " + std::to_string(res.offset));
  pugi::xml_node root = doc.child("opsa-mef");
  if (!root) throw Error("not an Open-PSA MEF document (missing <opsa-mef>)");
  OpsaReader r(out);
  r.read(root);
}

std::string write_open_psa(const Model& m) {
  struct Scope {
    Scope(const Model* m) { g_model_for_export = m; }
    ~Scope() { g_model_for_export = nullptr; }
  } scope(&m);
  std::ostringstream os;
  os << "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<opsa-mef";
  if (!m.name.empty()) os << " name=\"" << xml_escape(m.name) << "\"";
  os << ">\n<define-fault-tree name=\"" << xml_escape(m.name.empty() ? "FT" : m.name) << "\">\n";
  std::function<void(const Gate&)> formula;
  auto ref = [&](const std::string& id) {
    const ElemRef* r = m.find(id);
    if (r && r->kind == ElemKind::Gate && m.gates[r->index].anonymous) {
      formula(m.gates[r->index]);  // inline nested formula
      return;
    }
    const char* tag = !r ? "event" : r->kind == ElemKind::Gate ? "gate" : r->kind == ElemKind::Basic ? "basic-event" : "house-event";
    os << "<" << tag << " name=\"" << xml_escape(id) << "\"/>";
  };
  formula = [&](const Gate& g) {
    if (is_dynamic(g.op)) throw Error("dynamic gate '" + g.id + "' cannot be exported to Open-PSA");
    // Strict MEF: AND/OR need >= 2 distinct arguments. Duplicates are merged (x and x = x) and a
    // single remaining argument is written as a plain reference (pass-through).
    std::vector<std::string> ins = g.inputs;
    if (g.op == GateOp::And || g.op == GateOp::Or || g.op == GateOp::Nand || g.op == GateOp::Nor) {
      std::vector<std::string> u;
      for (auto& x : ins)
        if (std::find(u.begin(), u.end(), x) == u.end()) u.push_back(x);
      ins = std::move(u);
    }
    if (g.op == GateOp::Null || ((g.op == GateOp::And || g.op == GateOp::Or) && ins.size() == 1)) {
      ref(ins.at(0));
      return;
    }
    if ((g.op == GateOp::Nand || g.op == GateOp::Nor) && ins.size() == 1) {
      os << "<not>";
      ref(ins[0]);
      os << "</not>";
      return;
    }
    os << "<" << to_string(g.op);
    if (g.op == GateOp::AtLeast) os << " min=\"" << g.k << "\"";
    os << ">";
    for (auto& in : ins) ref(in);
    os << "</" << to_string(g.op) << ">";
  };
  for (auto& g : m.gates) {
    if (g.anonymous) continue;
    os << "  <define-gate name=\"" << xml_escape(g.id) << "\">";
    if (!g.label.empty()) os << "<label>" << xml_escape(g.label) << "</label>";
    formula(g);
    os << "</define-gate>\n";
  }
  os << "</define-fault-tree>\n<model-data>\n";
  for (auto& p : m.parameters) {
    os << "  <define-parameter name=\"" << xml_escape(p.id) << "\"";
    if (!p.unit.empty()) os << " unit=\"" << xml_escape(p.unit) << "\"";
    os << ">";
    expr_xml(p.uncertainty.empty() ? p.value : p.uncertainty, os);
    os << "</define-parameter>\n";
  }
  std::unordered_set<std::string> ccf_members;
  for (auto& c : m.ccf_groups) ccf_members.insert(c.members.begin(), c.members.end());
  for (auto& b : m.basic_events) {
    if (ccf_members.count(b.id)) continue;  // defined by the CCF group
    os << "  <define-basic-event name=\"" << xml_escape(b.id) << "\">";
    if (!b.label.empty()) os << "<label>" << xml_escape(b.label) << "</label>";
    switch (b.kind) {
      case BasicEvent::Kind::Probability: expr_xml(b.probability, os); break;
      case BasicEvent::Kind::Rate:
        if (b.repair_rate.empty()) {
          os << "<exponential>";
          expr_xml(b.rate, os);
          os << "<system-mission-time/></exponential>";
        } else {
          os << "<GLM><float value=\"0\"/>";
          expr_xml(b.rate, os);
          expr_xml(b.repair_rate, os);
          os << "<system-mission-time/></GLM>";
        }
        break;
      case BasicEvent::Kind::Unquantified: break;
    }
    os << "</define-basic-event>\n";
  }
  for (auto& h : m.house_events)
    os << "  <define-house-event name=\"" << xml_escape(h.id) << "\"><constant value=\"" << (h.state ? "true" : "false")
       << "\"/></define-house-event>\n";
  for (auto& c : m.ccf_groups) {
    os << "  <define-CCF-group name=\"" << xml_escape(c.id) << "\" model=\"" << to_string(c.model) << "\"><members>";
    for (auto& x : c.members) os << "<basic-event name=\"" << xml_escape(x) << "\"/>";
    os << "</members><distribution>";
    if (!c.rate.empty()) {
      os << "<exponential>";
      expr_xml(c.rate, os);
      os << "<system-mission-time/></exponential>";
    } else {
      expr_xml(c.probability, os);
    }
    os << "</distribution>";
    int first_level = c.model == CcfGroup::Model::Mgl ? 2 : 1;
    if (c.model == CcfGroup::Model::BetaFactor) {
      os << "<factor level=\"" << c.members.size() << "\">";
      expr_xml(c.factors.at(0), os);
      os << "</factor>";
    } else {
      os << "<factors>";
      for (size_t i = 0; i < c.factors.size(); ++i) {
        os << "<factor level=\"" << first_level + (int)i << "\">";
        expr_xml(c.factors[i], os);
        os << "</factor>";
      }
      os << "</factors>";
    }
    os << "</define-CCF-group>\n";
  }
  os << "</model-data>\n</opsa-mef>\n";
  return os.str();
}

}  // namespace vibefta::io
