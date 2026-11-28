// Risk-MEF JSON (FORMAT.md) reader and human-readable writer.
#include <cstring>
#include <set>
#include <sstream>

#include "vibefta/io.hpp"
#include "yyjson.h"

namespace vibefta::io {

namespace {

class JsonReader {
 public:
  JsonReader(LoadResult& out) : out_(out), m_(out.model) {}

  void read(const std::string& text) {
    yyjson_read_err err;
    yyjson_doc* doc = yyjson_read_opts(const_cast<char*>(text.data()), text.size(), 0, nullptr, &err);
    if (!doc) {
      size_t line = 1, col = 1;
      for (size_t i = 0; i < err.pos && i < text.size(); ++i) {
        if (text[i] == '\n') ++line, col = 1;
        else ++col;
      }
      error("E-JSON", std::string("invalid JSON: ") + err.msg, "line " + std::to_string(line) + ", column " + std::to_string(col));
      return;
    }
    struct Guard {
      yyjson_doc* d;
      ~Guard() { yyjson_doc_free(d); }
    } g{doc};
    yyjson_val* root = yyjson_doc_get_root(doc);
    if (!yyjson_is_obj(root)) {
      error("E-JSON", "the model must be a JSON object", "");
      return;
    }
    static const std::set<std::string> known = {"$schema", "format", "version", "name", "description", "units",
                                                "missionTime", "top", "parameters", "basicEvents", "houseEvents",
                                                "gates", "ccfGroups"};
    for_keys(root, "model", [&](const std::string& k, yyjson_val* v) {
      if (!known.count(k)) error("E-UNKNOWN-KEY", "unknown top-level section '" + k + "'", k);
      (void)v;
    });
    std::string fmt = str(yyjson_obj_get(root, "format"), "format");
    if (fmt != "risk-mef") error("E-FORMAT", "\"format\" must be \"risk-mef\" (found \"" + fmt + "\")", "format");
    std::string ver = str(yyjson_obj_get(root, "version"), "version");
    if (ver.rfind("1.", 0) != 0) error("E-VERSION", "unsupported version \"" + ver + "\" (this reader supports 1.x)", "version");
    m_.name = str(yyjson_obj_get(root, "name"), "name");
    m_.description = str(yyjson_obj_get(root, "description"), "description");
    if (yyjson_val* u = yyjson_obj_get(root, "units")) {
      std::string t = str(yyjson_obj_get(u, "time"), "units.time");
      if (!t.empty()) m_.time_unit = t;
    }
    if (yyjson_val* mt = yyjson_obj_get(root, "missionTime")) {
      if (!yyjson_is_num(mt)) error("E-TYPE", "missionTime must be a number", "missionTime");
      else {
        m_.mission_time = yyjson_get_num(mt);
        m_.mission_time_set = true;
      }
    }
    if (yyjson_val* t = yyjson_obj_get(root, "top")) {
      if (yyjson_is_str(t)) m_.tops.push_back(yyjson_get_str(t));
      else if (yyjson_is_arr(t)) {
        size_t i, n;
        yyjson_val* x;
        yyjson_arr_foreach(t, i, n, x) m_.tops.push_back(str(x, "top"));
      } else error("E-TYPE", "top must be a name or a list of names", "top");
    }
    section(root, "parameters", [&](const std::string& id, yyjson_val* v) { parameter(id, v); });
    section(root, "basicEvents", [&](const std::string& id, yyjson_val* v) { basic(id, v); });
    section(root, "houseEvents", [&](const std::string& id, yyjson_val* v) { house(id, v); });
    section(root, "gates", [&](const std::string& id, yyjson_val* v) { gate(id, v, false); });
    section(root, "ccfGroups", [&](const std::string& id, yyjson_val* v) { ccf(id, v); });
  }

 private:
  void error(const char* code, const std::string& msg, const std::string& where) {
    out_.diagnostics.push_back({Diagnostic::Error, code, msg, where});
  }
  std::string str(yyjson_val* v, const std::string& where) {
    if (!v) return {};
    if (yyjson_is_str(v)) return std::string(yyjson_get_str(v), yyjson_get_len(v));
    error("E-TYPE", "expected a string", where);
    return {};
  }
  /// number -> its shortest text; string -> as is
  std::string expr_of(yyjson_val* v, const std::string& where) {
    if (yyjson_is_num(v)) return fmt_number(yyjson_get_num(v));
    if (yyjson_is_str(v)) return std::string(yyjson_get_str(v), yyjson_get_len(v));
    error("E-TYPE", "expected a number or a formula string", where);
    return "0";
  }
  template <class F>
  void for_keys(yyjson_val* obj, const std::string& where, F f) {
    std::set<std::string> seen;
    size_t i, n;
    yyjson_val *k, *v;
    yyjson_obj_foreach(obj, i, n, k, v) {
      std::string key(yyjson_get_str(k), yyjson_get_len(k));
      if (!seen.insert(key).second) error("E-DUPLICATE-KEY", "key '" + key + "' appears twice in " + where, key);
      f(key, v);
    }
  }
  template <class F>
  void section(yyjson_val* root, const char* name, F f) {
    yyjson_val* s = yyjson_obj_get(root, name);
    if (!s) return;
    if (!yyjson_is_obj(s)) {
      error("E-TYPE", std::string("\"") + name + "\" must be an object (name -> definition)", name);
      return;
    }
    for_keys(s, name, f);
  }
  void check_keys(yyjson_val* obj, const std::string& id, std::initializer_list<const char*> allowed) {
    for_keys(obj, "'" + id + "'", [&](const std::string& k, yyjson_val*) {
      for (const char* a : allowed)
        if (k == a) return;
      error("E-UNKNOWN-KEY", "'" + id + "': unknown field '" + k + "'", id);
    });
  }

  void parameter(const std::string& id, yyjson_val* v) {
    Parameter p;
    p.id = id;
    if (yyjson_is_obj(v)) {
      check_keys(v, id, {"value", "unit", "uncertainty", "source", "label", "description"});
      yyjson_val* val = yyjson_obj_get(v, "value");
      if (!val) error("E-MISSING", "parameter '" + id + "' has no value", id);
      else p.value = expr_of(val, id);
      p.unit = str(yyjson_obj_get(v, "unit"), id);
      if (yyjson_val* u = yyjson_obj_get(v, "uncertainty")) p.uncertainty = expr_of(u, id);
      p.source = str(yyjson_obj_get(v, "source"), id);
      p.label = str(yyjson_obj_get(v, "label"), id);
    } else {
      p.value = expr_of(v, id);
    }
    m_.parameters.push_back(std::move(p));
  }

  void basic(const std::string& id, yyjson_val* v) {
    BasicEvent be;
    be.id = id;
    if (yyjson_is_num(v) || yyjson_is_str(v)) {
      be.kind = BasicEvent::Kind::Probability;
      be.probability = expr_of(v, id);
    } else if (yyjson_is_obj(v)) {
      check_keys(v, id, {"label", "description", "source", "probability", "rate", "repairRate", "dormancy"});
      be.label = str(yyjson_obj_get(v, "label"), id);
      be.description = str(yyjson_obj_get(v, "description"), id);
      be.source = str(yyjson_obj_get(v, "source"), id);
      yyjson_val* p = yyjson_obj_get(v, "probability");
      yyjson_val* r = yyjson_obj_get(v, "rate");
      yyjson_val* mu = yyjson_obj_get(v, "repairRate");
      if (p && r) error("E-QUANTIFICATION", "basic event '" + id + "' has both 'probability' and 'rate'", id);
      if (mu && !r) error("E-QUANTIFICATION", "basic event '" + id + "': 'repairRate' requires 'rate'", id);
      if (p) {
        be.kind = BasicEvent::Kind::Probability;
        be.probability = expr_of(p, id);
      } else if (r) {
        be.kind = BasicEvent::Kind::Rate;
        be.rate = expr_of(r, id);
        if (mu) be.repair_rate = expr_of(mu, id);
      }
      if (yyjson_val* d = yyjson_obj_get(v, "dormancy")) be.dormancy = yyjson_get_num(d);
    } else {
      error("E-TYPE", "basic event '" + id + "' must be a number or an object", id);
    }
    m_.basic_events.push_back(std::move(be));
  }

  void house(const std::string& id, yyjson_val* v) {
    HouseEvent h;
    h.id = id;
    if (yyjson_is_bool(v)) h.state = yyjson_get_bool(v);
    else if (yyjson_is_obj(v)) {
      check_keys(v, id, {"state", "label"});
      yyjson_val* s = yyjson_obj_get(v, "state");
      if (!yyjson_is_bool(s)) error("E-TYPE", "house event '" + id + "' needs \"state\": true or false", id);
      else h.state = yyjson_get_bool(s);
      h.label = str(yyjson_obj_get(v, "label"), id);
    } else {
      error("E-TYPE", "house event '" + id + "' must be true, false or {\"state\": ...}", id);
    }
    m_.house_events.push_back(std::move(h));
  }

  /// Reads a gate definition; returns the gate id (nested gates get "<parent>#n").
  std::string gate(const std::string& id, yyjson_val* v, bool anonymous) {
    if (!yyjson_is_obj(v)) {
      error("E-TYPE", "gate '" + id + "' must be an object like {\"or\": [...]}", id);
      return id;
    }
    Gate g;
    g.id = id;
    g.anonymous = anonymous;
    int n_ops = 0;
    yyjson_val* args = nullptr;
    for_keys(v, "gate '" + id + "'", [&](const std::string& k, yyjson_val* x) {
      if (k == "label") {
        g.label = str(x, id);
        return;
      }
      if (k == "of") return;  // atleast inputs
      GateOp op;
      if (!parse_gate_op(k, &op)) {
        error("E-UNKNOWN-KEY", "gate '" + id + "': unknown operator or field '" + k + "'", id);
        return;
      }
      ++n_ops;
      g.op = op;
      if (op == GateOp::AtLeast) {
        if (!yyjson_is_int(x) && !(yyjson_is_num(x) && yyjson_get_num(x) == (int)yyjson_get_num(x)))
          error("E-TYPE", "gate '" + id + "': \"atleast\" must be an integer, inputs go in \"of\"", id);
        else g.k = (int)yyjson_get_num(x);
        args = yyjson_obj_get(v, "of");
        if (!args) error("E-MISSING", "gate '" + id + "': atleast needs \"of\": [...]", id);
      } else {
        args = x;
      }
    });
    if (n_ops != 1) {
      error("E-GATE", "gate '" + id + "' must have exactly one operator (and, or, atleast, not, xor, ...)", id);
      m_.gates.push_back(std::move(g));
      return id;
    }
    size_t index = m_.gates.size();
    m_.gates.push_back(g);  // reserve position (nested gates follow)
    std::vector<std::string> inputs;
    int nested = 0;
    auto add_input = [&](yyjson_val* x) {
      if (yyjson_is_str(x)) inputs.emplace_back(yyjson_get_str(x), yyjson_get_len(x));
      else if (yyjson_is_obj(x)) inputs.push_back(gate(id + "#" + std::to_string(++nested), x, true));
      else error("E-TYPE", "gate '" + id + "': inputs must be names or nested gates", id);
    };
    if (args) {
      if (yyjson_is_arr(args)) {
        size_t i, n;
        yyjson_val* x;
        yyjson_arr_foreach(args, i, n, x) add_input(x);
      } else {
        add_input(args);  // e.g. {"not": "x"}
      }
    }
    m_.gates[index].inputs = std::move(inputs);
    return id;
  }

  void ccf(const std::string& id, yyjson_val* v) {
    CcfGroup c;
    c.id = id;
    if (!yyjson_is_obj(v)) {
      error("E-TYPE", "CCF group '" + id + "' must be an object", id);
      return;
    }
    check_keys(v, id, {"model", "members", "rate", "probability", "beta", "factors", "alpha", "phi", "testing", "label"});
    std::string model = str(yyjson_obj_get(v, "model"), id);
    if (!parse_ccf_model(model, &c.model)) error("E-CCF", "CCF group '" + id + "': unknown model '" + model + "'", id);
    c.label = str(yyjson_obj_get(v, "label"), id);
    if (yyjson_val* mem = yyjson_obj_get(v, "members"); yyjson_is_arr(mem)) {
      size_t i, n;
      yyjson_val* x;
      yyjson_arr_foreach(mem, i, n, x) c.members.push_back(str(x, id));
    } else {
      error("E-CCF", "CCF group '" + id + "' needs \"members\": [...]", id);
    }
    if (yyjson_val* r = yyjson_obj_get(v, "rate")) c.rate = expr_of(r, id);
    if (yyjson_val* p = yyjson_obj_get(v, "probability")) c.probability = expr_of(p, id);
    auto list = [&](const char* key) {
      yyjson_val* a = yyjson_obj_get(v, key);
      if (!a) return;
      if (!yyjson_is_arr(a)) {
        error("E-TYPE", "CCF group '" + id + "': \"" + key + "\" must be a list", id);
        return;
      }
      size_t i, n;
      yyjson_val* x;
      yyjson_arr_foreach(a, i, n, x) c.factors.push_back(expr_of(x, id));
    };
    switch (c.model) {
      case CcfGroup::Model::BetaFactor:
        if (yyjson_val* b = yyjson_obj_get(v, "beta")) c.factors.push_back(expr_of(b, id));
        break;
      case CcfGroup::Model::Mgl: list("factors"); break;
      case CcfGroup::Model::AlphaFactor: list("alpha"); break;
      case CcfGroup::Model::PhiFactor: list("phi"); break;
    }
    std::string testing = str(yyjson_obj_get(v, "testing"), id);
    if (!testing.empty() && testing != "staggered" && testing != "non-staggered")
      error("E-CCF", "CCF group '" + id + "': testing must be \"staggered\" or \"non-staggered\"", id);
    c.staggered = testing == "staggered";
    m_.ccf_groups.push_back(std::move(c));
  }

  LoadResult& out_;
  Model& m_;
};

// ------------------------------------------------------------------ writer
std::string quote(const std::string& s) {
  std::string o = "\"";
  for (unsigned char c : s) {
    switch (c) {
      case '"': o += "\\\""; break;
      case '\\': o += "\\\\"; break;
      case '\n': o += "\\n"; break;
      case '\r': o += "\\r"; break;
      case '\t': o += "\\t"; break;
      default:
        if (c < 0x20) {
          char buf[8];
          std::snprintf(buf, sizeof buf, "\\u%04x", c);
          o += buf;
        } else {
          o += (char)c;
        }
    }
  }
  return o + "\"";
}

/// Writes an expression: a JSON number if it is a plain number, else a string.
std::string jexpr(const std::string& e) {
  char* end = nullptr;
  double v = std::strtod(e.c_str(), &end);
  if (!e.empty() && end && *end == 0) return fmt_number(v);
  return quote(e);
}

struct GateWriter {
  const Model& m;
  std::string formula(const Gate& g) const {
    std::ostringstream os;
    auto in = [&](const std::string& id) -> std::string {
      const ElemRef* r = m.find(id);
      if (r && r->kind == ElemKind::Gate && m.gates[r->index].anonymous) return formula(m.gates[r->index]);
      return quote(id);
    };
    os << "{";
    if (!g.label.empty()) os << "\"label\": " << quote(g.label) << ", ";
    if (g.op == GateOp::AtLeast) {
      os << "\"atleast\": " << g.k << ", \"of\": [";
    } else if ((g.op == GateOp::Not || g.op == GateOp::Null) && g.inputs.size() == 1) {
      os << quote(to_string(g.op)) << ": " << in(g.inputs[0]) << "}";
      return os.str();
    } else {
      os << quote(to_string(g.op)) << ": [";
    }
    for (size_t i = 0; i < g.inputs.size(); ++i) os << (i ? ", " : "") << in(g.inputs[i]);
    os << "]}";
    return os.str();
  }
};

}  // namespace

void read_json(const std::string& text, LoadResult& out) {
  JsonReader r(out);
  r.read(text);
}

std::string write_json(const Model& m) {
  std::ostringstream os;
  os << "{\n  \"format\": \"risk-mef\",\n  \"version\": \"1.0\"";
  if (!m.name.empty()) os << ",\n  \"name\": " << quote(m.name);
  if (!m.description.empty()) os << ",\n  \"description\": " << quote(m.description);
  os << ",\n  \"units\": {\"time\": " << quote(m.time_unit) << "}";
  if (m.mission_time_set) os << ",\n  \"missionTime\": " << fmt_number(m.mission_time);
  if (!m.tops.empty()) {
    if (m.tops.size() == 1) os << ",\n  \"top\": " << quote(m.tops[0]);
    else {
      os << ",\n  \"top\": [";
      for (size_t i = 0; i < m.tops.size(); ++i) os << (i ? ", " : "") << quote(m.tops[i]);
      os << "]";
    }
  }
  auto open = [&](const char* name, bool empty) {
    if (empty) return false;
    os << ",\n\n  \"" << name << "\": {";
    return true;
  };
  bool first;
  if (open("parameters", m.parameters.empty())) {
    first = true;
    for (auto& p : m.parameters) {
      os << (first ? "\n    " : ",\n    ") << quote(p.id) << ": ";
      first = false;
      if (p.unit.empty() && p.uncertainty.empty() && p.source.empty() && p.label.empty()) {
        os << jexpr(p.value);
        continue;
      }
      os << "{";
      if (!p.label.empty()) os << "\"label\": " << quote(p.label) << ", ";
      os << "\"value\": " << jexpr(p.value);
      if (!p.unit.empty()) os << ", \"unit\": " << quote(p.unit);
      if (!p.uncertainty.empty()) os << ", \"uncertainty\": " << jexpr(p.uncertainty);
      if (!p.source.empty()) os << ", \"source\": " << quote(p.source);
      os << "}";
    }
    os << "\n  }";
  }
  if (open("basicEvents", m.basic_events.empty())) {
    first = true;
    for (auto& b : m.basic_events) {
      os << (first ? "\n    " : ",\n    ") << quote(b.id) << ": {";
      first = false;
      std::vector<std::string> f;
      if (!b.label.empty()) f.push_back("\"label\": " + quote(b.label));
      if (!b.description.empty()) f.push_back("\"description\": " + quote(b.description));
      if (b.kind == BasicEvent::Kind::Probability) f.push_back("\"probability\": " + jexpr(b.probability));
      if (b.kind == BasicEvent::Kind::Rate) {
        f.push_back("\"rate\": " + jexpr(b.rate));
        if (!b.repair_rate.empty()) f.push_back("\"repairRate\": " + jexpr(b.repair_rate));
      }
      if (b.dormancy != 1.0) f.push_back("\"dormancy\": " + fmt_number(b.dormancy));
      if (!b.source.empty()) f.push_back("\"source\": " + quote(b.source));
      for (size_t i = 0; i < f.size(); ++i) os << (i ? ", " : "") << f[i];
      os << "}";
    }
    os << "\n  }";
  }
  if (open("houseEvents", m.house_events.empty())) {
    first = true;
    for (auto& h : m.house_events) {
      os << (first ? "\n    " : ",\n    ") << quote(h.id) << ": ";
      first = false;
      if (h.label.empty()) os << (h.state ? "true" : "false");
      else os << "{\"label\": " << quote(h.label) << ", \"state\": " << (h.state ? "true" : "false") << "}";
    }
    os << "\n  }";
  }
  {
    os << ",\n\n  \"gates\": {";
    GateWriter gw{m};
    first = true;
    for (auto& g : m.gates) {
      if (g.anonymous) continue;
      os << (first ? "\n    " : ",\n    ") << quote(g.id) << ": " << gw.formula(g);
      first = false;
    }
    os << "\n  }";
  }
  if (open("ccfGroups", m.ccf_groups.empty())) {
    first = true;
    for (auto& c : m.ccf_groups) {
      os << (first ? "\n    " : ",\n    ") << quote(c.id) << ": {";
      first = false;
      if (!c.label.empty()) os << "\"label\": " << quote(c.label) << ", ";
      os << "\"model\": " << quote(to_string(c.model)) << ", \"members\": [";
      for (size_t i = 0; i < c.members.size(); ++i) os << (i ? ", " : "") << quote(c.members[i]);
      os << "]";
      if (!c.rate.empty()) os << ", \"rate\": " << jexpr(c.rate);
      if (!c.probability.empty()) os << ", \"probability\": " << jexpr(c.probability);
      auto list = [&](const char* key) {
        os << ", \"" << key << "\": [";
        for (size_t i = 0; i < c.factors.size(); ++i) os << (i ? ", " : "") << jexpr(c.factors[i]);
        os << "]";
      };
      switch (c.model) {
        case CcfGroup::Model::BetaFactor:
          if (!c.factors.empty()) os << ", \"beta\": " << jexpr(c.factors[0]);
          break;
        case CcfGroup::Model::Mgl: list("factors"); break;
        case CcfGroup::Model::AlphaFactor:
          list("alpha");
          if (c.staggered) os << ", \"testing\": \"staggered\"";
          break;
        case CcfGroup::Model::PhiFactor: list("phi"); break;
      }
      os << "}";
    }
    os << "\n  }";
  }
  os << "\n}\n";
  return os.str();
}

}  // namespace vibefta::io
