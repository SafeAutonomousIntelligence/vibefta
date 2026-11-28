#include "vibefta/instance.hpp"

#include <cctype>
#include <limits>
#include <unordered_map>

namespace vibefta {

namespace {

double binom(int n, int k) {
  double r = 1;
  for (int i = 1; i <= k; ++i) r = r * (n - k + i) / i;
  return r;
}

/// Wraps an expression so it can be embedded in a larger formula: plain numbers and names as is,
/// names with '-' or '.' in backticks, everything else in parentheses.
std::string embed(const std::string& e, const Model& m) {
  const ElemRef* r = m.find(e);
  if (r && r->kind == ElemKind::Param) {
    bool plain = !e.empty() && (std::isalpha((unsigned char)e[0]) || e[0] == '_');
    for (char c : e) plain &= std::isalnum((unsigned char)c) || c == '_';
    return plain ? e : "`" + e + "`";
  }
  return "(" + e + ")";
}

bool is_zero_literal(const std::string& e) {
  char* end = nullptr;
  double v = std::strtod(e.c_str(), &end);
  return end != e.c_str() && *end == 0 && v == 0.0;
}

/// Fraction f_k of the member total for one specific k-subset (k = 1..n), as an expression.
/// Returns "" when the fraction is known to be zero.
std::string ccf_fraction(const CcfGroup& g, int k, const Model& m) {
  const int n = (int)g.members.size();
  auto F = [&](int level) -> std::string {  // factor for a level (missing levels are zero)
    int idx = -1;
    switch (g.model) {
      case CcfGroup::Model::BetaFactor: idx = 0; break;
      case CcfGroup::Model::Mgl: idx = level - 2; break;
      default: idx = level - 1; break;
    }
    if (idx < 0 || idx >= (int)g.factors.size()) return "0";
    return g.factors[idx];
  };
  char buf[64];
  switch (g.model) {
    case CcfGroup::Model::BetaFactor:
      if (k == 1) return "1 - " + embed(F(0), m);
      if (k == n) return embed(F(0), m);
      return "";
    case CcfGroup::Model::Mgl: {
      // f_k = w1..wk (1 - w_{k+1}) / C(n-1, k-1), w1 = 1, w_{n+1} = 0
      std::string prod;
      for (int i = 2; i <= k; ++i) {
        std::string w = F(i);
        if (is_zero_literal(w)) return "";
        prod += (prod.empty() ? "" : " * ") + embed(w, m);
      }
      std::string next = k < n ? F(k + 1) : "0";
      std::string e = prod.empty() ? "1" : prod;
      if (!is_zero_literal(next)) e = "(" + e + ") * (1 - " + embed(next, m) + ")";
      std::snprintf(buf, sizeof buf, " / %.17g", binom(n - 1, k - 1));
      return e + buf;
    }
    case CcfGroup::Model::AlphaFactor: {
      std::string ak = F(k);
      if (is_zero_literal(ak)) return "";
      std::snprintf(buf, sizeof buf, "%.17g", binom(n - 1, k - 1));
      if (g.staggered) return embed(ak, m) + " / " + buf;
      std::string at;
      for (int j = 1; j <= n; ++j) {
        std::string aj = F(j);
        if (is_zero_literal(aj)) continue;
        at += (at.empty() ? "" : " + ") + std::to_string(j) + " * " + embed(aj, m);
      }
      return std::to_string(k) + " * " + embed(ak, m) + " / (" + buf + " * (" + at + "))";
    }
    case CcfGroup::Model::PhiFactor: {
      std::string pk = F(k);
      if (is_zero_literal(pk)) return "";
      return embed(pk, m);
    }
  }
  return "";
}

}  // namespace

Instance Instance::build(const Model& m, expr::Mode mode) {
  Instance in;
  in.model_ = &m;
  std::unordered_map<std::string, const std::string*> param_src;
  for (auto& p : m.parameters)
    param_src[p.id] = (mode == expr::Mode::Sample && !p.uncertainty.empty()) ? &p.uncertainty : &p.value;
  expr::Compiler c(in.prog_, [&](const std::string& name) -> const std::string* {
    auto it = param_src.find(name);
    return it == param_src.end() ? nullptr : it->second;
  });

  std::vector<int> group_of(m.basic_events.size(), -1);
  for (size_t gi = 0; gi < m.ccf_groups.size(); ++gi)
    for (auto& mem : m.ccf_groups[gi].members)
      if (const ElemRef* r = m.find(mem); r && r->kind == ElemKind::Basic) group_of[r->index] = (int)gi;

  in.event_atoms_.assign(m.basic_events.size(), {});
  for (size_t i = 0; i < m.basic_events.size(); ++i) {
    if (group_of[i] >= 0) continue;
    const BasicEvent& be = m.basic_events[i];
    Atom a;
    a.name = be.id;
    a.basic_event = (int)i;
    try {
      switch (be.kind) {
        case BasicEvent::Kind::Probability: a.pq_reg = c.compile_probability(be.probability); break;
        case BasicEvent::Kind::Rate:
          a.rate_reg = c.compile(be.rate);
          if (be.repair_rate.empty()) {
            a.pq_reg = c.emit_pq(expr::Op::PqExp, {a.rate_reg, in.prog_.time_reg});
          } else {
            a.repair_reg = c.compile(be.repair_rate);
            a.pq_reg = c.emit_pq(expr::Op::PqRepair, {a.rate_reg, a.repair_reg, in.prog_.time_reg});
          }
          in.prog_.uses_time = true;
          break;
        case BasicEvent::Kind::Unquantified: break;
      }
    } catch (const Error& e) {
      throw Error("basic event '" + be.id + "': " + e.what());
    }
    in.event_atoms_[i].push_back((uint32_t)in.atoms_.size());
    in.atoms_.push_back(std::move(a));
  }

  // CCF expansion: one atom per k-subset with a non-zero fraction
  for (size_t gi = 0; gi < m.ccf_groups.size(); ++gi) {
    const CcfGroup& g = m.ccf_groups[gi];
    const int n = (int)g.members.size();
    std::vector<int> member_be(n, -1);
    for (int i = 0; i < n; ++i)
      if (const ElemRef* r = m.find(g.members[i]); r && r->kind == ElemKind::Basic) member_be[i] = (int)r->index;
    for (int k = 1; k <= n; ++k) {
      std::string frac = ccf_fraction(g, k, m);
      if (frac.empty()) continue;
      uint32_t pq, rate_reg = UINT32_MAX;
      try {
        if (!g.rate.empty()) {
          // rate scaling: q_k(t) = 1 - exp(-f_k * lambda * t)
          rate_reg = c.compile("(" + frac + ") * " + embed(g.rate, m));
          pq = c.emit_pq(expr::Op::PqExp, {rate_reg, in.prog_.time_reg});
          in.prog_.uses_time = true;
        } else {
          // probability scaling (Open-PSA): p_k = f_k * Q
          pq = c.emit_pq(expr::Op::PqProb, {c.compile("(" + frac + ") * " + embed(g.probability, m))});
        }
      } catch (const Error& e) {
        throw Error("CCF group '" + g.id + "': " + e.what());
      }
      // all k-subsets in lexicographic order
      std::vector<int> idx(k);
      for (int i = 0; i < k; ++i) idx[i] = i;
      for (;;) {
        Atom a;
        a.name = g.id + "/";
        for (int i = 0; i < k; ++i) a.name += (i ? "+" : "") + g.members[idx[i]];
        a.pq_reg = pq;
        a.rate_reg = rate_reg;
        a.ccf_group = (int)gi;
        uint32_t ai = (uint32_t)in.atoms_.size();
        for (int i = 0; i < k; ++i)
          if (member_be[idx[i]] >= 0) in.event_atoms_[member_be[idx[i]]].push_back(ai);
        in.atoms_.push_back(std::move(a));
        int j = k - 1;
        while (j >= 0 && idx[j] == n - k + j) --j;
        if (j < 0) break;
        ++idx[j];
        for (int i = j + 1; i < k; ++i) idx[i] = idx[i - 1] + 1;
      }
    }
  }
  return in;
}

void Instance::eval_atoms(const double* times, int W, expr::Mode mode, uint64_t seed, uint64_t first_sample,
                          std::vector<double>& p, std::vector<double>& q, std::vector<double>* rate,
                          std::vector<double>* repair) const {
  regs_.assign((size_t)prog_.nregs * W, 0.0);
  for (int l = 0; l < W; ++l) regs_[(size_t)prog_.time_reg * W + l] = times[l];
  prog_.eval(regs_.data(), W, mode, seed, first_sample);
  p.resize(atoms_.size() * (size_t)W);
  q.resize(atoms_.size() * (size_t)W);
  for (size_t a = 0; a < atoms_.size(); ++a) {
    uint32_t r = atoms_[a].pq_reg;
    for (int l = 0; l < W; ++l) {
      if (r == UINT32_MAX) {
        p[a * W + l] = std::numeric_limits<double>::quiet_NaN();
        q[a * W + l] = std::numeric_limits<double>::quiet_NaN();
      } else {
        p[a * W + l] = regs_[(size_t)r * W + l];
        q[a * W + l] = regs_[(size_t)(r + 1) * W + l];
      }
    }
  }
  auto copy = [&](std::vector<double>* out, uint32_t Atom::*reg) {
    if (!out) return;
    out->assign(atoms_.size() * (size_t)W, 0.0);
    for (size_t a = 0; a < atoms_.size(); ++a) {
      uint32_t r = atoms_[a].*reg;
      if (r == UINT32_MAX) continue;
      for (int l = 0; l < W; ++l) (*out)[a * W + l] = regs_[(size_t)r * W + l];
    }
  };
  copy(rate, &Atom::rate_reg);
  copy(repair, &Atom::repair_reg);
}

}  // namespace vibefta
