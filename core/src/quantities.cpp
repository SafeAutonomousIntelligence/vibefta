#include "vibefta/quantities.hpp"

#include <algorithm>
#include <cmath>
#include <limits>

#include "vibefta/fmath.hpp"

namespace vibefta {

namespace {
constexpr int kMaxTile = 256;  // lanes per sweep (fewer for large circuits: lanes_for)
}

Curve curve(const Compiled& c, const Instance& in, size_t root, const std::vector<double>& times) {
  Curve out;
  out.t = times;
  out.P.resize(times.size());
  out.Q.resize(times.size());
  std::vector<double> p, q;
  const int kTile = lanes_for(c, kMaxTile);
  for (size_t t0 = 0; t0 < times.size(); t0 += kTile) {
    int W = (int)std::min<size_t>(kTile, times.size() - t0);
    in.eval_atoms(&times[t0], W, expr::Mode::Point, 0, 0, p, q);
    Values v = evaluate(c, p, q, W);
    for (int l = 0; l < W; ++l) {
      out.P[t0 + l] = v.rootP[root * W + l];
      out.Q[t0 + l] = v.rootQ[root * W + l];
    }
  }
  return out;
}

std::vector<double> frequency(const Compiled& c, const Instance& in, size_t root, const std::vector<double>& times,
                              bool positive_part_only) {
  std::vector<double> w(times.size(), 0.0), p, q, rate;
  const size_t A = in.atoms().size();
  std::vector<double> p1(A), q1(A);
  for (size_t k = 0; k < times.size(); ++k) {
    in.eval_atoms(&times[k], 1, expr::Mode::Point, 0, 0, p, q, &rate);
    Adjoints adj = adjoints(c, p, q, root);
    double sum = 0;
    for (size_t a = 0; a < A; ++a) {
      if (rate[a] <= 0) continue;
      double B = adj.T1[a] - adj.T0[a];
      if (positive_part_only && B < 0) continue;
      sum += B * rate[a] * q[a];
    }
    w[k] = sum;
  }
  return w;
}

double mttf(const Compiled& c, const Instance& in, size_t root, double* err) {
  // reliability at "infinity": every exponential atom failed, probability atoms unchanged
  std::vector<double> p, q, rate;
  double tinf = 1e300;
  in.eval_atoms(&tinf, 1, expr::Mode::Point, 0, 0, p, q, &rate);
  {
    Values v = evaluate(c, p, q, 1);
    if (v.rootQ[root] > 1e-15) {
      if (err) *err = 0;
      return std::numeric_limits<double>::infinity();
    }
  }
  const int kTile = lanes_for(c, kMaxTile);
  // characteristic time: 1 / (sum of failure rates)
  double lam = 0;
  for (double r : rate) lam += r;
  const double tau = lam > 0 ? 1.0 / lam : 1.0;
  // exp-sinh: t = tau * exp(pi/2 sinh x), dt/dx = t * pi/2 cosh x
  auto integrate_level = [&](double h, double xmax, bool odd_only, std::vector<double>& xs) {
    xs.clear();
    for (double x = -xmax; x <= xmax + 1e-12; x += h) {
      long k = std::lround((x + xmax) / h);
      if (odd_only && (k % 2 == 0)) continue;
      xs.push_back(x);
    }
    double sum = 0;
    std::vector<double> ts(xs.size());
    for (size_t i = 0; i < xs.size(); ++i) ts[i] = tau * fm::exp(M_PI / 2 * std::sinh(xs[i]));
    for (size_t t0 = 0; t0 < ts.size(); t0 += kTile) {
      int W = (int)std::min<size_t>(kTile, ts.size() - t0);
      in.eval_atoms(&ts[t0], W, expr::Mode::Point, 0, 0, p, q);
      Values v = evaluate(c, p, q, W);
      for (int l = 0; l < W; ++l) {
        double x = xs[t0 + l], t = ts[t0 + l];
        sum += v.rootQ[root * W + l] * t * (M_PI / 2) * std::cosh(x);
      }
    }
    return sum;
  };
  const double xmax = 4.0;  // t from tau*e^-42.9 to tau*e^42.9
  std::vector<double> xs;
  double h = 0.5;
  double s = integrate_level(h, xmax, false, xs);
  double I = s * h, prev = I;
  for (int level = 0; level < 10; ++level) {
    h /= 2;
    s += integrate_level(h, xmax, true, xs);
    I = s * h;
    if (std::fabs(I - prev) <= 1e-13 * std::fabs(I)) break;
    prev = I;
  }
  if (err) *err = std::fabs(I - prev);
  return I;
}

std::vector<double> uncertainty_samples(const Compiled& c, const Instance& sample_instance, size_t root,
                                        double time, size_t samples, uint64_t seed) {
  std::vector<double> out(samples), p, q;
  const int kTile = lanes_for(c, kMaxTile);
  std::vector<double> times(kTile, time);
  for (size_t s0 = 0; s0 < samples; s0 += kTile) {
    int W = (int)std::min<size_t>(kTile, samples - s0);
    sample_instance.eval_atoms(times.data(), W, expr::Mode::Sample, seed, s0, p, q);
    Values v = evaluate(c, p, q, W);
    for (int l = 0; l < W; ++l) out[s0 + l] = v.rootP[root * W + l];
  }
  return out;
}

}  // namespace vibefta
