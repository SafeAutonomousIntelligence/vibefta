// Importance: sign-free adjoint sweep over frozen circuits (DESIGN §6, verified in R2/R3).
//
// Forward: P, Q per node (no subtraction). Backward: two non-negative adjoints per node,
// A_P = dP_top/dP[v], A_Q = dP_top/dQ[v]; a complemented edge swaps them. Per input slot x:
//   T1_x += A_P[v] * P(hi) + A_Q[v] * Q(hi),   T0_x += A_P[v] * P(lo) + A_Q[v] * Q(lo)
// (values seen through the edges). With p and q treated as independent, T1 = dP/dp, T0 = dP/dq,
// and Birnbaum B = T1 - T0 exactly. A sub-module input is seeded with (T1, T0) on its output
// (chain rule). All values here are for one lane.
#include <cmath>

#include "vibefta/circuit.hpp"

namespace vibefta {

Adjoints adjoints(const Compiled& c, const std::vector<double>& p, const std::vector<double>& q, size_t root) {
  const size_t M = c.modules.size();
  std::vector<std::vector<double>> P(M), Q(M);       // per module node values
  std::vector<std::vector<double>> inP(M), inQ(M);   // per module input slot values
  auto out_val = [&](size_t mi, uint32_t k, double* a, double* b) {
    uint32_t e = c.modules[mi].circuit.outputs[k];
    double x = P[mi][e >> 1], y = Q[mi][e >> 1];
    if (e & 1u) std::swap(x, y);
    *a = x;
    *b = y;
  };
  // forward
  for (size_t mi = 0; mi < M; ++mi) {
    const auto& cm = c.modules[mi];
    const Circuit& ci = cm.circuit;
    inP[mi].resize(cm.inputs.size());
    inQ[mi].resize(cm.inputs.size());
    for (size_t s = 0; s < cm.inputs.size(); ++s) {
      const ValueRef& r = cm.inputs[s];
      if (r.kind == ValueRef::Atom) {
        inP[mi][s] = p[r.index];
        inQ[mi][s] = q[r.index];
      } else {
        out_val(r.index, r.output, &inP[mi][s], &inQ[mi][s]);
      }
    }
    const size_t N = ci.size();
    P[mi].assign(N, 0.0);
    Q[mi].assign(N, 0.0);
    P[mi][0] = 1.0;
    for (size_t i = 1; i < N; ++i) {
      const uint32_t v = ci.var[i], lo = ci.lo[i], hi = ci.hi[i];
      const double px = inP[mi][v], qx = inQ[mi][v];
      double Ph = P[mi][hi >> 1], Qh = Q[mi][hi >> 1], Pl = P[mi][lo >> 1], Ql = Q[mi][lo >> 1];
      if (hi & 1u) std::swap(Ph, Qh);
      if (lo & 1u) std::swap(Pl, Ql);
      P[mi][i] = px * Ph + qx * Pl;
      Q[mi][i] = px * Qh + qx * Ql;
    }
  }
  Adjoints out;
  out.T1.assign(p.size(), 0.0);
  out.T0.assign(p.size(), 0.0);
  const ValueRef& rr = c.roots.at(root);
  // value of the root
  switch (rr.kind) {
    case ValueRef::Constant:
      out.P = rr.constant_true ? 1 : 0;
      out.Q = 1 - out.P;
      return out;
    case ValueRef::Atom:
      out.P = rr.negated ? q[rr.index] : p[rr.index];
      out.Q = rr.negated ? p[rr.index] : q[rr.index];
      (rr.negated ? out.T0 : out.T1)[rr.index] = 1.0;
      return out;
    case ValueRef::Module:
      out_val(rr.index, rr.output, &out.P, &out.Q);
      if (rr.negated) std::swap(out.P, out.Q);
      break;
  }
  // seeds on module outputs: (dP_top/dP_out, dP_top/dQ_out)
  std::vector<std::vector<std::pair<double, double>>> seed(M);
  for (size_t mi = 0; mi < M; ++mi) seed[mi].assign(c.modules[mi].circuit.outputs.size(), {0.0, 0.0});
  seed[rr.index][rr.output] = rr.negated ? std::make_pair(0.0, 1.0) : std::make_pair(1.0, 0.0);
  std::vector<double> AP, AQ;
  for (size_t mi = M; mi-- > 0;) {  // parents before children
    const auto& cm = c.modules[mi];
    const Circuit& ci = cm.circuit;
    bool any = false;
    for (auto& s : seed[mi]) any |= s.first != 0 || s.second != 0;
    if (!any) continue;
    const size_t N = ci.size();
    AP.assign(N, 0.0);
    AQ.assign(N, 0.0);
    for (size_t k = 0; k < ci.outputs.size(); ++k) {
      uint32_t e = ci.outputs[k];
      double sp = seed[mi][k].first, sq = seed[mi][k].second;
      if (e & 1u) std::swap(sp, sq);  // output value = node value seen through the edge
      AP[e >> 1] += sp;
      AQ[e >> 1] += sq;
    }
    std::vector<double> T1(cm.inputs.size(), 0.0), T0(cm.inputs.size(), 0.0);
    for (size_t i = N; i-- > 1;) {
      const double ap = AP[i], aq = AQ[i];
      if (ap == 0 && aq == 0) continue;
      const uint32_t v = ci.var[i], lo = ci.lo[i], hi = ci.hi[i];
      const double px = inP[mi][v], qx = inQ[mi][v];
      double Ph = P[mi][hi >> 1], Qh = Q[mi][hi >> 1], Pl = P[mi][lo >> 1], Ql = Q[mi][lo >> 1];
      if (hi & 1u) std::swap(Ph, Qh);
      if (lo & 1u) std::swap(Pl, Ql);
      T1[v] += ap * Ph + aq * Qh;
      T0[v] += ap * Pl + aq * Ql;
      // propagate to children (complemented edge swaps the adjoint pair)
      if (hi & 1u) {
        AQ[hi >> 1] += ap * px;
        AP[hi >> 1] += aq * px;
      } else {
        AP[hi >> 1] += ap * px;
        AQ[hi >> 1] += aq * px;
      }
      if (lo & 1u) {
        AQ[lo >> 1] += ap * qx;
        AP[lo >> 1] += aq * qx;
      } else {
        AP[lo >> 1] += ap * qx;
        AQ[lo >> 1] += aq * qx;
      }
    }
    for (size_t s = 0; s < cm.inputs.size(); ++s) {
      const ValueRef& r = cm.inputs[s];
      if (r.kind == ValueRef::Atom) {
        out.T1[r.index] += T1[s];
        out.T0[r.index] += T0[s];
      } else {
        seed[r.index][r.output].first += T1[s];
        seed[r.index][r.output].second += T0[s];
      }
    }
  }
  return out;
}

}  // namespace vibefta
