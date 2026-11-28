#include "vibefta/expr.hpp"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstring>
#include <sstream>

#include "vibefta/fmath.hpp"
#include "vibefta/model.hpp"

namespace vibefta::expr {

namespace {

constexpr int kMaxDepth = 256;  // expression nesting and parameter-chain limit (bounded recursion)

// ---------------------------------------------------------------- function signatures
struct FuncDef {
  const char* name;
  Op op;
  std::vector<const char*> params;
  size_t n_required;
  // defaults for optional params: "t" = time, "=<k>" = copy of param k, number otherwise
  std::vector<const char*> defaults;
};

const std::vector<FuncDef>& funcs() {
  static const std::vector<FuncDef> f = {
      {"exp", Op::Exp, {"x"}, 1, {}},
      {"log", Op::Log, {"x"}, 1, {}},
      {"ln", Op::Log, {"x"}, 1, {}},
      {"log10", Op::Log10, {"x"}, 1, {}},
      {"sqrt", Op::Sqrt, {"x"}, 1, {}},
      {"abs", Op::Abs, {"x"}, 1, {}},
      {"pow", Op::Pow, {"x", "y"}, 2, {}},
      {"exponential", Op::Exponential, {"rate", "t"}, 1, {"t"}},
      {"weibull", Op::Weibull, {"scale", "shape", "t0", "t"}, 2, {"0", "t"}},
      {"glm", Op::Glm, {"gamma", "rate", "repair", "t"}, 3, {"t"}},
      {"periodic_test", Op::PeriodicTest, {"rate", "interval", "first", "t"}, 2, {"=1", "t"}},
      {"normal", Op::Normal, {"mean", "sd"}, 2, {}},
      {"uniform", Op::Uniform, {"min", "max"}, 2, {}},
      {"gamma", Op::Gamma, {"k", "theta"}, 2, {}},
      {"beta", Op::Beta, {"a", "b"}, 2, {}},
  };
  return f;
}
const FuncDef* find_func(const std::string& n) {
  for (auto& f : funcs())
    if (n == f.name) return &f;
  return nullptr;
}

class Parser {
 public:
  Parser(std::string_view s, Ast& ast) : s_(s), ast_(ast) {}
  int parse_all() {
    int r = expr(0, 0);
    ws();
    if (pos_ != s_.size()) fail("unexpected '" + std::string(1, s_[pos_]) + "'");
    return r;
  }

 private:
  [[noreturn]] void fail(const std::string& msg) {
    throw Error("in formula \"" + std::string(s_) + "\" at position " + std::to_string(pos_ + 1) + ": " + msg);
  }
  void ws() {
    while (pos_ < s_.size() && std::isspace((unsigned char)s_[pos_])) ++pos_;
  }
  bool eat(char c) {
    ws();
    if (pos_ < s_.size() && s_[pos_] == c) {
      ++pos_;
      return true;
    }
    return false;
  }
  int node(Op op, std::vector<int> args = {}, double v = 0, std::string name = {}) {
    ast_.nodes.push_back({op, v, std::move(name), std::move(args)});
    return (int)ast_.nodes.size() - 1;
  }
  static int prec(char c) {
    switch (c) {
      case '+': case '-': return 1;
      case '*': case '/': return 2;
      case '^': return 4;
    }
    return -1;
  }
  int expr(int min_prec, int depth) {
    if (depth > kMaxDepth) fail("formula is nested too deeply");
    int lhs = unary(depth);
    for (;;) {
      ws();
      if (pos_ >= s_.size()) break;
      char c = s_[pos_];
      bool dstar = c == '*' && pos_ + 1 < s_.size() && s_[pos_ + 1] == '*';
      if (dstar) c = '^';
      int p = prec(c);
      if (p < 0 || p < min_prec) break;
      pos_ += dstar ? 2 : 1;
      int rhs = expr(c == '^' ? p : p + 1, depth + 1);
      Op op = c == '+' ? Op::Add : c == '-' ? Op::Sub : c == '*' ? Op::Mul : c == '/' ? Op::Div : Op::Pow;
      lhs = node(op, {lhs, rhs});
    }
    return lhs;
  }
  int unary(int depth) {
    if (eat('-')) return node(Op::Neg, {expr(3, depth + 1)});
    if (eat('+')) return expr(3, depth + 1);
    return primary(depth);
  }
  std::string ident() {
    size_t b = pos_;
    while (pos_ < s_.size() && (std::isalnum((unsigned char)s_[pos_]) || s_[pos_] == '_')) ++pos_;
    return std::string(s_.substr(b, pos_ - b));
  }
  int primary(int depth) {
    ws();
    if (pos_ >= s_.size()) fail("unexpected end of formula");
    char c = s_[pos_];
    if (c == '(') {
      ++pos_;
      int r = expr(0, depth + 1);
      if (!eat(')')) fail("missing ')'");
      return r;
    }
    if (std::isdigit((unsigned char)c) || c == '.') {
      std::string tmp(s_.substr(pos_, std::min<size_t>(64, s_.size() - pos_)));
      char* end = nullptr;
      double v = std::strtod(tmp.c_str(), &end);
      size_t used = end - tmp.c_str();
      if (used == 0) fail("bad number");
      pos_ += used;
      return node(Op::Const, {}, v);
    }
    if (c == '`') {
      size_t e = s_.find('`', pos_ + 1);
      if (e == std::string_view::npos) fail("missing closing backtick");
      std::string name(s_.substr(pos_ + 1, e - pos_ - 1));
      pos_ = e + 1;
      return node(Op::Param, {}, 0, name);
    }
    if (std::isalpha((unsigned char)c) || c == '_') {
      std::string name = ident();
      if (eat('(')) return call(name, depth);
      if (name == "t" || name == "time") return node(Op::Time);
      if (name == "inf") return node(Op::Const, {}, INFINITY);
      return node(Op::Param, {}, 0, name);
    }
    fail("unexpected '" + std::string(1, c) + "'");
  }
  int call(const std::string& name, int depth) {
    // collect positional and named arguments
    std::vector<int> pos_args;
    std::vector<std::pair<std::string, int>> named;
    if (!eat(')')) {
      do {
        ws();
        size_t save = pos_;
        std::string key = ident();
        if (!key.empty() && eat('=')) {
          named.push_back({key, expr(0, depth + 1)});
        } else {
          pos_ = save;
          if (!named.empty()) fail("positional argument after named argument in " + name + "()");
          pos_args.push_back(expr(0, depth + 1));
        }
      } while (eat(','));
      if (!eat(')')) fail("missing ')' after arguments of " + name + "()");
    }
    if (name == "min" || name == "max") {
      if (!named.empty() || pos_args.size() < 2) fail(name + "() needs at least two arguments");
      return node(name == "min" ? Op::Min : Op::Max, pos_args);
    }
    if (name == "lognormal") return lognormal(pos_args, named);
    const FuncDef* f = find_func(name);
    if (!f) fail("unknown function '" + name + "'");
    return bind(*f, pos_args, named);
  }
  int bind(const FuncDef& f, const std::vector<int>& pos_args, const std::vector<std::pair<std::string, int>>& named) {
    std::vector<int> args(f.params.size(), -1);
    if (pos_args.size() > f.params.size()) fail(std::string("too many arguments for ") + f.name + "()");
    for (size_t i = 0; i < pos_args.size(); ++i) args[i] = pos_args[i];
    for (auto& [k, v] : named) {
      size_t i = 0;
      while (i < f.params.size() && k != f.params[i]) ++i;
      if (i == f.params.size()) fail(std::string("unknown argument '") + k + "' for " + f.name + "()");
      if (args[i] >= 0) fail(std::string("argument '") + k + "' given twice in " + f.name + "()");
      args[i] = v;
    }
    for (size_t i = 0; i < args.size(); ++i) {
      if (args[i] >= 0) continue;
      if (i < f.n_required) fail(std::string("missing argument '") + f.params[i] + "' for " + f.name + "()");
      const char* d = f.defaults[i - f.n_required];
      if (!std::strcmp(d, "t")) args[i] = node(Op::Time);
      else if (d[0] == '=') args[i] = args[std::atoi(d + 1)];
      else args[i] = node(Op::Const, {}, std::atof(d));
    }
    return node(f.op, args);
  }
  int lognormal(const std::vector<int>& pos_args, const std::vector<std::pair<std::string, int>>& named) {
    auto has = [&](const char* k) {
      for (auto& [n, v] : named)
        if (n == k) return true;
      return false;
    };
    if (has("mu") || has("sigma")) {
      static const FuncDef f{"lognormal", Op::LognormalMuSigma, {"mu", "sigma"}, 2, {}};
      return bind(f, pos_args, named);
    }
    if (has("median")) {
      static const FuncDef f{"lognormal", Op::LognormalMedian, {"median", "ef", "level"}, 2, {"0.95"}};
      return bind(f, pos_args, named);
    }
    static const FuncDef f{"lognormal", Op::Lognormal, {"mean", "ef", "level"}, 2, {"0.95"}};
    return bind(f, pos_args, named);
  }

  std::string_view s_;
  Ast& ast_;
  size_t pos_ = 0;
};

// ---------------------------------------------------------------- printing
const char* op_name(Op op, std::vector<const char*>* params) {
  for (auto& f : funcs())
    if (f.op == op) {
      if (params) *params = f.params;
      return f.name;
    }
  switch (op) {
    case Op::Lognormal: if (params) *params = {"mean", "ef", "level"}; return "lognormal";
    case Op::LognormalMedian: if (params) *params = {"median", "ef", "level"}; return "lognormal";
    case Op::LognormalMuSigma: if (params) *params = {"mu", "sigma"}; return "lognormal";
    case Op::Min: return "min";
    case Op::Max: return "max";
    default: return nullptr;
  }
}

std::string fmt_num(double v) {
  char buf[40];
  for (int prec = 6; prec <= 17; ++prec) {
    std::snprintf(buf, sizeof buf, "%.*g", prec, v);
    if (std::strtod(buf, nullptr) == v) break;
  }
  return buf;
}

void print(const Ast& a, int n, std::ostringstream& os, int parent_prec) {
  const auto& nd = a.nodes[n];
  auto bin = [&](const char* sym, int p, bool right_assoc) {
    bool paren = p < parent_prec;
    if (paren) os << '(';
    print(a, nd.args[0], os, right_assoc ? p + 1 : p);
    os << ' ' << sym << ' ';
    print(a, nd.args[1], os, right_assoc ? p : p + 1);
    if (paren) os << ')';
  };
  switch (nd.op) {
    case Op::Const: os << fmt_num(nd.value); return;
    case Op::Time: os << 't'; return;
    case Op::Param: {
      bool plain = !nd.name.empty() && (std::isalpha((unsigned char)nd.name[0]) || nd.name[0] == '_');
      for (char c : nd.name) plain &= std::isalnum((unsigned char)c) || c == '_';
      if (nd.name == "t" || nd.name == "time" || find_func(nd.name)) plain = false;
      if (plain) os << nd.name;
      else os << '`' << nd.name << '`';
      return;
    }
    case Op::Neg: os << '-'; print(a, nd.args[0], os, 3); return;
    case Op::Add: bin("+", 1, false); return;
    case Op::Sub: bin("-", 1, false); return;
    case Op::Mul: bin("*", 2, false); return;
    case Op::Div: bin("/", 2, false); return;
    case Op::Pow: bin("^", 4, true); return;
    default: break;
  }
  std::vector<const char*> params;
  const char* fn = op_name(nd.op, &params);
  os << (fn ? fn : "?") << '(';
  bool named = nd.op != Op::Min && nd.op != Op::Max && params.size() > 1;
  for (size_t i = 0; i < nd.args.size(); ++i) {
    // omit defaults that are plain time
    if (named && i < params.size() && !std::strcmp(params[i], "t") && a.nodes[nd.args[i]].op == Op::Time) continue;
    if (i) os << ", ";
    if (named && i < params.size()) os << params[i] << '=';
    print(a, nd.args[i], os, 0);
  }
  os << ')';
}

}  // namespace

bool is_deviate(Op op) {
  switch (op) {
    case Op::Lognormal: case Op::LognormalMedian: case Op::LognormalMuSigma:
    case Op::Normal: case Op::Uniform: case Op::Gamma: case Op::Beta:
      return true;
    default:
      return false;
  }
}

Ast parse(std::string_view src) {
  Ast ast;
  Parser p(src, ast);
  ast.root = p.parse_all();
  return ast;
}

std::string to_string(const Ast& ast) {
  std::ostringstream os;
  print(ast, ast.root, os, 0);
  return os.str();
}

std::vector<std::string> references(const Ast& ast) {
  std::vector<std::string> out;
  for (auto& n : ast.nodes)
    if (n.op == Op::Param && std::find(out.begin(), out.end(), n.name) == out.end()) out.push_back(n.name);
  return out;
}

// ---------------------------------------------------------------- compiler
uint32_t Compiler::constant(double v) {
  uint64_t key;
  std::memcpy(&key, &v, sizeof key);
  auto it = const_memo_.find(key);
  if (it != const_memo_.end()) return it->second;
  uint32_t r = prog_.new_reg();
  prog_.code.push_back({Op::Const, r, 0, 0, 0, 0, v});
  const_memo_.emplace(key, r);
  return r;
}

uint32_t Compiler::param(const std::string& name) {
  auto it = param_memo_.find(name);
  if (it != param_memo_.end()) return it->second;
  if (std::find(in_progress_.begin(), in_progress_.end(), name) != in_progress_.end())
    throw Error("parameter '" + name + "' is defined in terms of itself");
  if (in_progress_.size() > (size_t)kMaxDepth) throw Error("parameter definitions are nested too deeply");
  const std::string* src = lookup_ ? lookup_(name) : nullptr;
  if (!src) throw Error("unknown parameter '" + name + "'");
  in_progress_.push_back(name);
  uint32_t r = compile(*src);
  in_progress_.pop_back();
  param_memo_.emplace(name, r);
  return r;
}

uint32_t Compiler::compile(const std::string& src) {
  char* end = nullptr;
  double v = std::strtod(src.c_str(), &end);
  if (end != src.c_str()) {
    while (*end && std::isspace((unsigned char)*end)) ++end;
    if (*end == 0) return constant(v);
  }
  if (lookup_ && lookup_(src)) return param(src);  // whole string is a parameter name (may contain '-' or '.')
  Ast ast = parse(src);
  return compile_ast(ast, ast.root);
}

uint32_t Compiler::compile_ast(const Ast& ast, int n) {
  const auto& nd = ast.nodes[n];
  switch (nd.op) {
    case Op::Const: return constant(nd.value);
    case Op::Time: prog_.uses_time = true; return prog_.time_reg;
    case Op::Param: return param(nd.name);
    default: break;
  }
  std::vector<uint32_t> a;
  for (int c : nd.args) a.push_back(compile_ast(ast, c));
  if ((nd.op == Op::Min || nd.op == Op::Max) && a.size() > 2) {
    uint32_t acc = a[0];
    for (size_t i = 1; i < a.size(); ++i) {
      uint32_t r = prog_.new_reg();
      prog_.code.push_back({nd.op, r, acc, a[i]});
      acc = r;
    }
    return acc;
  }
  uint32_t r = prog_.new_reg();
  Instr ins{nd.op, r};
  if (a.size() > 0) ins.a = a[0];
  if (a.size() > 1) ins.b = a[1];
  if (a.size() > 2) ins.c = a[2];
  if (a.size() > 3) ins.d = a[3];
  if (is_deviate(nd.op)) prog_.has_deviates = true;
  prog_.code.push_back(ins);
  return r;
}

uint32_t Compiler::emit_pq(Op op, const std::vector<uint32_t>& a) {
  uint32_t r = prog_.new_reg(2);
  Instr ins{op, r};
  if (a.size() > 0) ins.a = a[0];
  if (a.size() > 1) ins.b = a[1];
  if (a.size() > 2) ins.c = a[2];
  if (a.size() > 3) ins.d = a[3];
  prog_.code.push_back(ins);
  return r;
}

uint32_t Compiler::compile_probability(const std::string& src) {
  // whole-expression lifetime functions get closed-form (p, q) without cancellation
  char* end = nullptr;
  std::strtod(src.c_str(), &end);
  bool is_number = end != src.c_str() && *end == 0;
  if (!is_number && !(lookup_ && lookup_(src))) {
    Ast ast = parse(src);
    const auto& root = ast.nodes[ast.root];
    auto args = [&]() {
      std::vector<uint32_t> a;
      for (int c : root.args) a.push_back(compile_ast(ast, c));
      return a;
    };
    switch (root.op) {
      case Op::Exponential: prog_.uses_time = true; return emit_pq(Op::PqExp, args());
      case Op::Weibull: prog_.uses_time = true; return emit_pq(Op::PqWeibull, args());
      case Op::PeriodicTest: prog_.uses_time = true; return emit_pq(Op::PqPeriodic, args());
      case Op::Glm: prog_.uses_time = true; return emit_pq(Op::PqGlm, args());
      default: return emit_pq(Op::PqProb, {compile_ast(ast, ast.root)});
    }
  }
  return emit_pq(Op::PqProb, {compile(src)});
}

// ---------------------------------------------------------------- evaluation
double inv_norm_cdf(double p) {
  static const double a[] = {-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
                             1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00};
  static const double b[] = {-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
                             6.680131188771972e+01, -1.328068155288572e+01};
  static const double c[] = {-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
                             -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00};
  static const double d[] = {7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
                             3.754408661907416e+00};
  if (p <= 0) return -INFINITY;
  if (p >= 1) return INFINITY;
  const double plow = 0.02425, phigh = 1 - plow;
  double q, r, x;
  if (p < plow) {
    q = fm::sqrt(-2 * fm::log(p));
    x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  } else if (p <= phigh) {
    q = p - 0.5;
    r = q * q;
    x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q /
        (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
  } else {
    q = fm::sqrt(-2 * fm::log(1 - p));
    x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) /
        ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  // one Halley refinement step
  double e = 0.5 * fm::erfc(-x / fm::sqrt(2.0)) - p;
  double u = e * fm::sqrt(2 * M_PI) * fm::exp(x * x / 2);
  return x - u / (1 + x * u / 2);
}

namespace {

// Counter-based stream (splitmix64) seeded from (seed, sample, instruction): results do not
// depend on the lane width or on evaluation order.
struct Stream {
  uint64_t s;
  Stream(uint64_t seed, uint64_t sample, uint64_t instr) {
    s = seed ^ (sample * 0x9E3779B97F4A7C15ULL) ^ (instr * 0xD1B54A32D192ED03ULL);
    next();
    next();
  }
  uint64_t next() {
    uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
  }
  double uniform() { return ((next() >> 11) + 0.5) * (1.0 / 9007199254740992.0); }
  double normal() { return inv_norm_cdf(uniform()); }
  double gamma(double k) {
    if (k <= 0) return 0;
    if (k < 1) return gamma(k + 1) * fm::pow(uniform(), 1.0 / k);
    double d = k - 1.0 / 3, c = 1 / fm::sqrt(9 * d);
    for (;;) {
      double x, v;
      do {
        x = normal();
        v = 1 + c * x;
      } while (v <= 0);
      v = v * v * v;
      double u = uniform();
      if (u < 1 - 0.0331 * x * x * x * x) return d * v;
      if (fm::log(u) < 0.5 * x * x + d * (1 - v + fm::log(v))) return d * v;
    }
  }
};

inline double sigma_from_ef(double ef, double level) { return fm::log(ef) / inv_norm_cdf(level); }

// (p, q) of a periodically tested component (perfect, instantaneous tests)
inline void periodic(double rate, double interval, double first, double t, double* p, double* q) {
  double since = t;
  if (t >= first && interval > 0) since = std::fmod(t - first, interval);
  double x = rate * since;
  *p = -fm::expm1(-x);
  *q = fm::exp(-x);
}

}  // namespace

void Program::eval(double* regs, int W, Mode mode, uint64_t seed, uint64_t first_sample) const {
  auto R = [&](uint32_t r) { return regs + (size_t)r * W; };
  for (size_t ii = 0; ii < code.size(); ++ii) {
    const Instr& in = code[ii];
    double* o = R(in.dst);
    const double* A = R(in.a);
    const double* B = R(in.b);
    const double* C = R(in.c);
    const double* D = R(in.d);
    switch (in.op) {
      case Op::Const: for (int l = 0; l < W; ++l) o[l] = in.imm; break;
      case Op::Neg: for (int l = 0; l < W; ++l) o[l] = -A[l]; break;
      case Op::Add: for (int l = 0; l < W; ++l) o[l] = A[l] + B[l]; break;
      case Op::Sub: for (int l = 0; l < W; ++l) o[l] = A[l] - B[l]; break;
      case Op::Mul: for (int l = 0; l < W; ++l) o[l] = A[l] * B[l]; break;
      case Op::Div: for (int l = 0; l < W; ++l) o[l] = A[l] / B[l]; break;
      case Op::Pow: for (int l = 0; l < W; ++l) o[l] = fm::pow(A[l], B[l]); break;
      case Op::Exp: for (int l = 0; l < W; ++l) o[l] = fm::exp(A[l]); break;
      case Op::Log: for (int l = 0; l < W; ++l) o[l] = fm::log(A[l]); break;
      case Op::Log10: for (int l = 0; l < W; ++l) o[l] = fm::log10(A[l]); break;
      case Op::Sqrt: for (int l = 0; l < W; ++l) o[l] = fm::sqrt(A[l]); break;
      case Op::Abs: for (int l = 0; l < W; ++l) o[l] = std::fabs(A[l]); break;
      case Op::Min: for (int l = 0; l < W; ++l) o[l] = std::min(A[l], B[l]); break;
      case Op::Max: for (int l = 0; l < W; ++l) o[l] = std::max(A[l], B[l]); break;
      case Op::Exponential: for (int l = 0; l < W; ++l) o[l] = -fm::expm1(-A[l] * B[l]); break;
      case Op::Weibull:
        for (int l = 0; l < W; ++l) {
          double t = D[l] - C[l];
          o[l] = t <= 0 ? 0.0 : -fm::expm1(-fm::pow(t / A[l], B[l]));
        }
        break;
      case Op::Glm:
        for (int l = 0; l < W; ++l) {
          double g = A[l], lam = B[l], mu = C[l], t = D[l], s = lam + mu;
          o[l] = s <= 0 ? g : (lam * -fm::expm1(-s * t) + s * g * fm::exp(-s * t)) / s;
        }
        break;
      case Op::PeriodicTest:
        for (int l = 0; l < W; ++l) {
          double p, q;
          periodic(A[l], B[l], C[l], D[l], &p, &q);
          o[l] = p;
        }
        break;
      case Op::PqProb:
        for (int l = 0; l < W; ++l) {
          o[l] = A[l];
          o[W + l] = 1.0 - A[l];
        }
        break;
      case Op::PqExp:
        for (int l = 0; l < W; ++l) {
          double x = A[l] * B[l];
          o[l] = -fm::expm1(-x);
          o[W + l] = fm::exp(-x);
        }
        break;
      case Op::PqRepair:
        for (int l = 0; l < W; ++l) {
          double lam = A[l], mu = B[l], t = C[l], s = lam + mu;
          if (s <= 0) {
            o[l] = 0;
            o[W + l] = 1;
            continue;
          }
          double e = fm::exp(-s * t);
          o[l] = lam * -fm::expm1(-s * t) / s;
          o[W + l] = (mu + lam * e) / s;
        }
        break;
      case Op::PqWeibull:
        for (int l = 0; l < W; ++l) {
          double t = D[l] - C[l];
          if (t <= 0) {
            o[l] = 0;
            o[W + l] = 1;
            continue;
          }
          double x = fm::pow(t / A[l], B[l]);
          o[l] = -fm::expm1(-x);
          o[W + l] = fm::exp(-x);
        }
        break;
      case Op::PqPeriodic:
        for (int l = 0; l < W; ++l) periodic(A[l], B[l], C[l], D[l], &o[l], &o[W + l]);
        break;
      case Op::PqGlm:
        for (int l = 0; l < W; ++l) {
          double g = A[l], lam = B[l], mu = C[l], t = D[l], s = lam + mu;
          if (s <= 0) {
            o[l] = g;
            o[W + l] = 1 - g;
            continue;
          }
          double e = fm::exp(-s * t);
          o[l] = (lam * -fm::expm1(-s * t) + s * g * e) / s;
          // q = 1 - p = (mu + (lam - s*g)*e)/s, sign-free whenever lam >= s*g
          double cq = lam - s * g;
          o[W + l] = cq >= 0 ? (mu + cq * e) / s : 1.0 - o[l];
        }
        break;
      case Op::Lognormal:
      case Op::LognormalMedian:
      case Op::LognormalMuSigma:
      case Op::Normal:
      case Op::Uniform:
      case Op::Gamma:
      case Op::Beta:
        for (int l = 0; l < W; ++l) {
          double a = A[l], b = B[l];
          if (mode == Mode::Point) {
            switch (in.op) {
              case Op::Lognormal: o[l] = a; break;
              case Op::LognormalMedian: { double s = sigma_from_ef(b, C[l]); o[l] = a * fm::exp(0.5 * s * s); break; }
              case Op::LognormalMuSigma: o[l] = fm::exp(a + 0.5 * b * b); break;
              case Op::Normal: o[l] = a; break;
              case Op::Uniform: o[l] = 0.5 * (a + b); break;
              case Op::Gamma: o[l] = a * b; break;
              case Op::Beta: o[l] = a / (a + b); break;
              default: break;
            }
            continue;
          }
          Stream rng(seed, first_sample + (uint64_t)l, ii);
          switch (in.op) {
            case Op::Lognormal: {
              double s = sigma_from_ef(b, C[l]);
              o[l] = fm::exp(fm::log(a) - 0.5 * s * s + s * rng.normal());
              break;
            }
            case Op::LognormalMedian: {
              double s = sigma_from_ef(b, C[l]);
              o[l] = a * fm::exp(s * rng.normal());
              break;
            }
            case Op::LognormalMuSigma: o[l] = fm::exp(a + b * rng.normal()); break;
            case Op::Normal: o[l] = a + b * rng.normal(); break;
            case Op::Uniform: o[l] = a + (b - a) * rng.uniform(); break;
            case Op::Gamma: o[l] = b * rng.gamma(a); break;
            case Op::Beta: {
              double x = rng.gamma(a), y = rng.gamma(b);
              o[l] = x / (x + y);
              break;
            }
            default: break;
          }
        }
        break;
      case Op::Time:
      case Op::Param:
        break;
    }
  }
}

}  // namespace vibefta::expr
