// fta — time-dependent and statistical quantities, all evaluated as lane sweeps over the compiled
// circuits (compile once, evaluate many). See DESIGN §6 for validity rules.
#pragma once

#include <string>
#include <vector>

#include "vibefta/circuit.hpp"
#include "vibefta/instance.hpp"

namespace vibefta {

/// Unavailability (P) and availability (Q) of root r at the given times.
struct Curve {
  std::vector<double> t, P, Q;
};
Curve curve(const Compiled& c, const Instance& in, size_t root, const std::vector<double>& times);

/// Unconditional failure frequency w(t) = sum_a B_a(t) * w_a(t), with w_a = lambda_a * q_a(t)
/// (exponential atoms; probability-type atoms are demands and contribute 0). For non-coherent
/// trees only positive Birnbaum terms are summed (a lower bound; flagged by the caller).
std::vector<double> frequency(const Compiled& c, const Instance& in, size_t root, const std::vector<double>& times,
                              bool positive_part_only);

/// MTTF = integral of R(t) over [0, inf) by double-exponential (exp-sinh) quadrature, lanes = nodes.
/// Returns +inf when R(inf) > 0. err receives the difference between the last two refinements.
double mttf(const Compiled& c, const Instance& in, size_t root, double* err);

/// Monte Carlo over parameter uncertainties (state-of-knowledge correlation); `sample_instance`
/// must be built in Sample mode from the same model. Returns the top probability of each sample.
std::vector<double> uncertainty_samples(const Compiled& c, const Instance& sample_instance, size_t root,
                                        double time, size_t samples, uint64_t seed);

}  // namespace vibefta
