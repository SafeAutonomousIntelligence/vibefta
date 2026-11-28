// fta — expression language (FORMAT.md §6) and vectorised ("lanes") evaluator.
//
//   numbers, names (parameters), t (time), + - * / ^, parentheses, functions with positional or
//   named arguments:  exp log log10 sqrt abs min max pow
//   exponential(rate, t=t)  weibull(scale, shape, t0=0, t=t)  glm(gamma, rate, repair, t=t)
//   periodic_test(rate, interval, first=interval, t=t)
//   lognormal(mean=, ef=, level=0.95) | lognormal(median=, ef=, level=0.95) | lognormal(mu=, sigma=)
//   normal(mean, sd)  uniform(min, max)  gamma(k, theta)  beta(a, b)
//   Names containing '-' or '.' are written in backticks: `pump-a.rate`.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace vibefta::expr {

enum class Op : uint8_t {
  Const, Time, Param,
  Neg, Add, Sub, Mul, Div, Pow,
  Exp, Log, Log10, Sqrt, Abs, Min, Max,
  Exponential,   // rate, t
  Weibull,       // scale, shape, t0, t
  Glm,           // gamma, rate, repair, t
  PeriodicTest,  // rate, interval, first, t
  Lognormal,     // mean, ef, level
  LognormalMedian,   // median, ef, level
  LognormalMuSigma,  // mu, sigma
  Normal, Uniform, Gamma, Beta,
  // basic-event (p, q) producers: write registers dst (p) and dst+1 (q)
  PqProb,      // p
  PqExp,       // rate, t
  PqRepair,    // rate, repair, t
  PqWeibull,   // scale, shape, t0, t
  PqPeriodic,  // rate, interval, first, t
  PqGlm,       // gamma, rate, repair, t
};

bool is_deviate(Op op);

struct Ast {
  struct Node {
    Op op;
    double value = 0;  // Const
    std::string name;  // Param
    std::vector<int> args;
  };
  std::vector<Node> nodes;
  int root = -1;
};

/// Parses an expression; throws vibefta::Error with a readable message on failure.
Ast parse(std::string_view src);
/// Prints the AST as an infix formula (named arguments for library functions).
std::string to_string(const Ast& ast);
/// Names of parameters referenced by an expression.
std::vector<std::string> references(const Ast& ast);

struct Instr {
  Op op;
  uint32_t dst;
  uint32_t a = 0, b = 0, c = 0, d = 0;
  double imm = 0;
};

enum class Mode : uint8_t { Point, Sample };

/// Straight-line register program; register r occupies regs[r*W, r*W+W).
class Program {
 public:
  std::vector<Instr> code;
  uint32_t nregs = 1;     // register 0 = time
  uint32_t time_reg = 0;
  bool has_deviates = false;
  bool uses_time = false;

  uint32_t new_reg(uint32_t n = 1) {
    uint32_t r = nregs;
    nregs += n;
    return r;
  }
  /// Evaluates for W lanes. regs must hold nregs*W doubles with the time register filled.
  /// In Sample mode lane l uses sample index (first_sample + l) of the counter-based RNG.
  void eval(double* regs, int W, Mode mode, uint64_t seed, uint64_t first_sample) const;
};

/// Compiles parameters and basic-event expressions into one Program (parameters memoised).
class Compiler {
 public:
  /// lookup(name) -> expression source of the parameter, or nullptr if unknown.
  using Lookup = std::function<const std::string*(const std::string&)>;
  Compiler(Program& prog, Lookup lookup) : prog_(prog), lookup_(std::move(lookup)) {}
  uint32_t compile(const std::string& src);
  uint32_t compile_ast(const Ast& ast, int node);
  uint32_t constant(double v);
  /// Emits a (p, q) producer; returns the register of p (q at +1).
  uint32_t emit_pq(Op op, const std::vector<uint32_t>& args);
  /// (p, q) for a probability expression; uses the precise closed form when the expression is
  /// a single lifetime function (exponential, weibull, periodic_test, glm).
  uint32_t compile_probability(const std::string& src);

 private:
  uint32_t param(const std::string& name);
  Program& prog_;
  Lookup lookup_;
  std::vector<std::string> in_progress_;
  std::unordered_map<std::string, uint32_t> param_memo_;
  std::unordered_map<uint64_t, uint32_t> const_memo_;
};

/// Inverse standard normal CDF.
double inv_norm_cdf(double p);

}  // namespace vibefta::expr
