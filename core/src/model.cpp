#include "vibefta/model.hpp"

#include <algorithm>
#include <cctype>
#include <unordered_set>

namespace vibefta {

namespace {
std::string lower(std::string s) {
  for (auto& c : s) c = (char)std::tolower((unsigned char)c);
  return s;
}
}  // namespace

const char* to_string(GateOp op) {
  switch (op) {
    case GateOp::And: return "and";
    case GateOp::Or: return "or";
    case GateOp::AtLeast: return "atleast";
    case GateOp::Not: return "not";
    case GateOp::Nand: return "nand";
    case GateOp::Nor: return "nor";
    case GateOp::Xor: return "xor";
    case GateOp::Iff: return "iff";
    case GateOp::Null: return "null";
    case GateOp::Pand: return "pand";
    case GateOp::Por: return "por";
    case GateOp::Spare: return "spare";
    case GateOp::Fdep: return "fdep";
    case GateOp::Seq: return "seq";
    case GateOp::Mutex: return "mutex";
  }
  return "?";
}

bool parse_gate_op(const std::string& s, GateOp* out) {
  static const std::pair<const char*, GateOp> table[] = {
      {"and", GateOp::And},   {"or", GateOp::Or},     {"atleast", GateOp::AtLeast},
      {"not", GateOp::Not},   {"nand", GateOp::Nand}, {"nor", GateOp::Nor},
      {"xor", GateOp::Xor},   {"iff", GateOp::Iff},   {"null", GateOp::Null},
      {"pand", GateOp::Pand}, {"por", GateOp::Por},   {"spare", GateOp::Spare},
      {"fdep", GateOp::Fdep}, {"seq", GateOp::Seq},   {"mutex", GateOp::Mutex},
  };
  std::string l = lower(s);
  for (auto& [name, op] : table)
    if (l == name) {
      *out = op;
      return true;
    }
  return false;
}

const char* to_string(CcfGroup::Model m) {
  switch (m) {
    case CcfGroup::Model::BetaFactor: return "beta-factor";
    case CcfGroup::Model::Mgl: return "MGL";
    case CcfGroup::Model::AlphaFactor: return "alpha-factor";
    case CcfGroup::Model::PhiFactor: return "phi-factor";
  }
  return "?";
}

bool parse_ccf_model(const std::string& s, CcfGroup::Model* out) {
  std::string l = lower(s);
  if (l == "beta-factor" || l == "beta") *out = CcfGroup::Model::BetaFactor;
  else if (l == "mgl") *out = CcfGroup::Model::Mgl;
  else if (l == "alpha-factor" || l == "alpha") *out = CcfGroup::Model::AlphaFactor;
  else if (l == "phi-factor" || l == "phi") *out = CcfGroup::Model::PhiFactor;
  else return false;
  return true;
}

void Model::build_index(std::vector<Diagnostic>* diags) {
  index_.clear();
  index_.reserve(gates.size() + basic_events.size() + house_events.size() + parameters.size() +
                 ccf_groups.size());
  auto add = [&](const std::string& id, ElemKind k, size_t i) {
    auto [it, ok] = index_.emplace(id, ElemRef{k, (uint32_t)i});
    if (!ok && diags)
      diags->push_back({Diagnostic::Error, "E-DUPLICATE-ID", "name '" + id + "' is defined more than once", id});
  };
  for (size_t i = 0; i < gates.size(); ++i) add(gates[i].id, ElemKind::Gate, i);
  for (size_t i = 0; i < basic_events.size(); ++i) add(basic_events[i].id, ElemKind::Basic, i);
  for (size_t i = 0; i < house_events.size(); ++i) add(house_events[i].id, ElemKind::House, i);
  for (size_t i = 0; i < parameters.size(); ++i) add(parameters[i].id, ElemKind::Param, i);
  for (size_t i = 0; i < ccf_groups.size(); ++i) add(ccf_groups[i].id, ElemKind::Ccf, i);
}

std::vector<std::string> Model::top_events() const {
  if (!tops.empty()) return tops;
  std::unordered_set<std::string> used;
  for (auto& g : gates)
    for (auto& in : g.inputs) used.insert(in);
  std::vector<std::string> out;
  for (auto& g : gates)
    if (!g.anonymous && !used.count(g.id)) out.push_back(g.id);
  return out;
}

bool validate(const Model& m, std::vector<Diagnostic>& d) {
  size_t errors_before = 0;
  for (auto& x : d) errors_before += x.severity == Diagnostic::Error;
  auto err = [&](const char* code, const std::string& msg, const std::string& where) {
    d.push_back({Diagnostic::Error, code, msg, where});
  };
  auto warn = [&](const char* code, const std::string& msg, const std::string& where) {
    d.push_back({Diagnostic::Warning, code, msg, where});
  };
  auto is_event = [&](const std::string& id) -> const ElemRef* {
    const ElemRef* r = m.find(id);
    if (r && (r->kind == ElemKind::Gate || r->kind == ElemKind::Basic || r->kind == ElemKind::House)) return r;
    return nullptr;
  };

  if (m.gates.empty()) err("E-NO-GATES", "the model has no gates", "");
  for (auto& g : m.gates) {
    const std::string who = g.anonymous ? g.id : g.id;
    if (g.inputs.empty()) err("E-NO-INPUTS", "gate '" + who + "' has no inputs", who);
    for (auto& in : g.inputs)
      if (!is_event(in)) err("E-UNDEFINED", "gate '" + who + "' uses undefined event '" + in + "'", who);
    size_t n = g.inputs.size();
    switch (g.op) {
      case GateOp::Not:
      case GateOp::Null:
        if (n != 1) err("E-ARITY", "'" + std::string(to_string(g.op)) + "' gate '" + who + "' needs exactly one input", who);
        break;
      case GateOp::Xor:
      case GateOp::Iff:
        if (n != 2) err("E-ARITY", "'" + std::string(to_string(g.op)) + "' gate '" + who + "' needs exactly two inputs", who);
        break;
      case GateOp::AtLeast:
        if (g.k < 1 || (size_t)g.k > n)
          err("E-K-RANGE", "atleast gate '" + who + "': k=" + std::to_string(g.k) + " must be between 1 and " +
                               std::to_string(n), who);
        break;
      default:
        break;
    }
  }
  // cycles (iterative DFS)
  std::vector<uint8_t> state(m.gates.size(), 0);
  for (size_t s = 0; s < m.gates.size(); ++s) {
    if (state[s]) continue;
    std::vector<std::pair<uint32_t, uint32_t>> st{{(uint32_t)s, 0}};
    state[s] = 1;
    while (!st.empty()) {
      auto& [gi, pos] = st.back();
      const Gate& g = m.gates[gi];
      if (pos < g.inputs.size()) {
        const ElemRef* r = is_event(g.inputs[pos++]);
        if (r && r->kind == ElemKind::Gate) {
          if (state[r->index] == 1) err("E-CYCLE", "cycle through gate '" + m.gates[r->index].id + "'", m.gates[r->index].id);
          else if (state[r->index] == 0) {
            state[r->index] = 1;
            st.push_back({r->index, 0});
          }
        }
      } else {
        state[gi] = 2;
        st.pop_back();
      }
    }
  }
  for (auto& t : m.tops) {
    const ElemRef* r = m.find(t);
    if (!r || (r->kind != ElemKind::Gate && r->kind != ElemKind::Basic))
      err("E-UNDEFINED", "top event '" + t + "' is not a gate or basic event", t);
  }
  // CCF
  std::unordered_set<std::string> ccf_members;
  for (auto& c : m.ccf_groups) {
    if (c.members.size() < 2) err("E-CCF", "CCF group '" + c.id + "' needs at least 2 members", c.id);
    if (c.rate.empty() == c.probability.empty())
      err("E-CCF", "CCF group '" + c.id + "' needs exactly one of 'rate' or 'probability'", c.id);
    size_t nf = c.factors.size(), mem = c.members.size();
    switch (c.model) {
      case CcfGroup::Model::BetaFactor:
        if (nf != 1) err("E-CCF", "beta-factor group '" + c.id + "' needs 'beta'", c.id);
        break;
      // Factors may stop below the group size: missing higher levels are zero (Open-PSA / SCRAM).
      case CcfGroup::Model::Mgl:
        if (nf < 1 || nf > mem - 1)
          err("E-CCF", "MGL group '" + c.id + "' needs 1.." + std::to_string(mem - 1) + " factors (levels 2.." + std::to_string(mem) + ")", c.id);
        break;
      case CcfGroup::Model::AlphaFactor:
      case CcfGroup::Model::PhiFactor:
        if (nf < 1 || nf > mem)
          err("E-CCF", std::string(to_string(c.model)) + " group '" + c.id + "' needs 1.." + std::to_string(mem) + " factors (levels 1.." + std::to_string(mem) + ")", c.id);
        break;
    }
    if (mem > 12) warn("W-CCF-LARGE", "CCF group '" + c.id + "' has " + std::to_string(mem) + " members; expansion creates up to 2^n events", c.id);
    for (auto& x : c.members) {
      const ElemRef* r = m.find(x);
      if (!r || r->kind != ElemKind::Basic) {
        err("E-CCF", "CCF group '" + c.id + "' member '" + x + "' is not a basic event", c.id);
        continue;
      }
      if (!ccf_members.insert(x).second) err("E-CCF", "basic event '" + x + "' is in more than one CCF group", c.id);
      if (m.basic_events[r->index].kind != BasicEvent::Kind::Unquantified)
        warn("W-CCF-MEMBER-QUANTIFIED", "CCF member '" + x + "' has its own quantification, which is ignored (the group supplies it)", x);
    }
  }
  if (!m.mission_time_set) warn("W-NO-MISSION-TIME", "no missionTime given; using 1 " + m.time_unit, "");
  size_t errors_after = 0;
  for (auto& x : d) errors_after += x.severity == Diagnostic::Error;
  return errors_after == errors_before;
}

}  // namespace vibefta
