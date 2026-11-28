// fta — math functions used by all numeric code.
// Single indirection point so that a correctly-rounded portable libm (CORE-MATH) can be
// substituted for bit-identical results across platforms (DESIGN §10).
#pragma once

#include <cmath>

namespace vibefta::fm {

inline double exp(double x) { return std::exp(x); }
inline double expm1(double x) { return std::expm1(x); }
inline double log(double x) { return std::log(x); }
inline double log1p(double x) { return std::log1p(x); }
inline double log10(double x) { return std::log10(x); }
inline double pow(double x, double y) { return std::pow(x, y); }
inline double sqrt(double x) { return std::sqrt(x); }  // IEEE exact everywhere
inline double erfc(double x) { return std::erfc(x); }

}  // namespace vibefta::fm
