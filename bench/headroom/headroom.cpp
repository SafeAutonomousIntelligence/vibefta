// headroom: how much smaller can the BDD of an fta PDAG module get under a better variable order?
//
// Reads module dumps written by fta (FTA_DUMP_MODULES, format in bench/headroom/README),
// rebuilds each selected module with CUDD 3.0.0 under (1) fta's portfolio orders with
// reordering disabled and (2) improved orders (sifting to convergence from the best static
// result, symmetric/group sifting, random restarts with dynamic sifting), and prints one TSV
// row per module.  Single-threaded; run several processes in parallel for throughput.
//
// Build (inside the fta-headroom image, see docker/cudd.Dockerfile and run.sh):
//   g++ -O2 -std=c++17 headroom.cpp -I/opt/cudd/include -L/opt/cudd/lib -lcudd -lm -o headroom
#include <algorithm>
#include <chrono>
#include <cinttypes>
#include <climits>
#include <ctime>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <random>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include <cudd.h>  // needs <cstdio>/<cstddef> first

namespace {

struct Gate {
  std::string type;  // and | or | xor | atleast
  int k = 0;
  std::vector<long> lits;
};

struct Module {
  std::string tree;
  int pass = 1;  // fta compile attempt this module belongs to (module indices restart at 0)
  int index = -1;
  int n = 0, g = 0, o = 0;
  std::string status;
  int chosen = 0;
  long circuit = 0, peak = 0;
  std::vector<std::vector<int>> orders;  // orders[k] = input indices, top first
  std::vector<Gate> gates;
  std::vector<long> outputs;
  bool complete = false;
  std::string signature() const {
    std::ostringstream s;
    s << n << ' ' << g << ' ' << o << '|';
    for (auto& ord : orders) {
      for (int v : ord) s << v << ' ';
      s << '|';
    }
    for (auto& gt : gates) {
      s << gt.type << ' ' << gt.k;
      for (long l : gt.lits) s << ' ' << l;
      s << ';';
    }
    for (long l : outputs) s << l << ' ';
    return s.str();
  }
  std::string id() const { return "p" + std::to_string(pass) + ".m" + std::to_string(index); }
};

struct Options {
  long max_live = 30000000;        // live-node cap per build (CUDD maxLive)
  long min_free_mb = 0;            // abort a phase when the machine's MemAvailable drops below
  double mem_gb = 2.0;             // hard memory cap per manager (CUDD maxMemory)
  double build_time = 120.0;       // CPU seconds per BDD build
  double sift_time = 180.0;        // CPU seconds per explicit Cudd_ReduceHeap pass
  double cheap = 60.0;             // symm/group passes only if the previous pass took less
  double budget = 900.0;           // wall seconds per module; later phases skipped/shortened
  int restarts = 5;                // random-restart orders
  unsigned long seed = 1;
  bool symm = true, group = true;  // extra reordering passes after SIFT_CONVERGE
  bool static_only = false;        // phase 1 only (sanity checks)
  std::string phase;               // run a single step (driver.py), e.g. static:0, rand:3
  // selection (union of the active criteria; if none is active, all modules)
  int min_inputs = -1;
  std::string largest;  // "", "circuit" or "peak"
  bool failed = false, failed_all = false;
  int only_pass = -1, only_module = -1;  // restrict to this pass / module index (job splitting)
  bool list = false;     // print selected modules ("file<TAB>module<TAB>inputs") and exit
  bool header = true;
  std::string orders_out;  // file to append best orders to
};

double now() {
  using namespace std::chrono;
  return duration<double>(steady_clock::now().time_since_epoch()).count();
}

[[noreturn]] void die(const std::string& msg) {
  std::fprintf(stderr, "headroom: %s\n", msg.c_str());
  std::exit(2);
}

std::string tree_name(const std::string& path) {
  std::string base = path.substr(path.find_last_of('/') + 1);
  auto dot = base.rfind(".txt");
  return dot == std::string::npos ? base : base.substr(0, dot);
}

std::vector<Module> parse(const std::string& path) {
  std::ifstream in(path);
  if (!in) die("cannot open " + path);
  std::vector<Module> mods;
  std::string line;
  Module* cur = nullptr;
  int lineno = 0, pass = 0;
  while (std::getline(in, line)) {
    ++lineno;
    std::istringstream ss(line);
    std::string kw;
    if (!(ss >> kw)) continue;
    auto bad = [&](const std::string& why) {
      die(path + ":" + std::to_string(lineno) + ": " + why);
    };
    if (kw == "module") {
      mods.emplace_back();
      cur = &mods.back();
      cur->tree = tree_name(path);
      std::string a, b, c, d, e, f, gg, h;
      ss >> cur->index >> a >> cur->n >> b >> cur->g >> c >> cur->o >> d >> cur->status >> e >>
          cur->chosen >> f >> cur->circuit >> gg >> cur->peak;
      if (!ss || a != "inputs" || b != "gates" || c != "outputs" || d != "status" ||
          e != "chosen" || f != "circuit" || gg != "peak")
        bad("malformed module header");
      if (cur->index == 0) ++pass;
      cur->pass = pass;
      continue;
    }
    if (!cur) bad("record before module header");
    if (kw == "order") {
      int k;
      ss >> k;
      std::vector<int> ord;
      int v;
      while (ss >> v) ord.push_back(v);
      if (k != (int)cur->orders.size()) bad("orders out of sequence");
      cur->orders.push_back(ord);
    } else if (kw == "gate") {
      Gate gt;
      int m;
      ss >> gt.type >> gt.k >> m;
      if (gt.type != "and" && gt.type != "or" && gt.type != "xor" && gt.type != "atleast")
        bad("unknown gate type " + gt.type);
      long l;
      while (ss >> l) gt.lits.push_back(l);
      if ((int)gt.lits.size() != m) bad("gate arity mismatch");
      cur->gates.push_back(gt);
    } else if (kw == "output") {
      long l;
      ss >> l;
      cur->outputs.push_back(l);
    } else if (kw == "end") {
      cur->complete = true;
      cur = nullptr;
    } else {
      bad("unknown record " + kw);
    }
  }
  // Validate complete modules.
  for (auto& m : mods) {
    if (!m.complete) continue;
    auto where = path + " module " + std::to_string(m.index) + ": ";
    if ((int)m.gates.size() != m.g) die(where + "gate count mismatch");
    if ((int)m.outputs.size() != m.o) die(where + "output count mismatch");
    for (auto& ord : m.orders) {
      if ((int)ord.size() != m.n) die(where + "order length != inputs");
      std::vector<char> seen(m.n, 0);
      for (int v : ord) {
        if (v < 0 || v >= m.n || seen[v]) die(where + "order is not a permutation");
        seen[v] = 1;
      }
    }
    auto check = [&](long l, long limit_ref) {
      if (l < 0)
        die(where + "negative literal " + std::to_string(l) +
            " (constant/unresolved) in dump; aborting");
      if ((l >> 1) >= limit_ref) die(where + "literal refers forward: " + std::to_string(l));
    };
    for (int i = 0; i < m.g; ++i)
      for (long l : m.gates[i].lits) check(l, m.n + i);
    for (long l : m.outputs) check(l, m.n + m.g);
  }
  return mods;
}

// ---------------------------------------------------------------- CUDD helpers

struct Limit {
  std::string why;  // empty = no limit hit
};

const char* err_name(DdManager* dd) {
  switch (Cudd_ReadErrorCode(dd)) {
    case CUDD_TOO_MANY_NODES: return "nodes";
    case CUDD_TIMEOUT_EXPIRED: return "time";
    case CUDD_MAX_MEM_EXCEEDED: return "mem";
    case CUDD_MEMORY_OUT: return "memout";
    case CUDD_TERMINATION: return "vmmem";  // only our memory guard terminates
    case CUDD_NO_ERROR: return "null";
    default: return "error";
  }
}

// A manager holding the built outputs of one module.
struct Built {
  DdManager* dd = nullptr;
  std::vector<DdNode*> outs;
  long size = -1;      // Cudd_SharingSize(outs), -1 = limit
  std::string why;     // limit reason
  double secs = 0;
  ~Built() { release(); }
  void release() {
    if (dd) Cudd_Quit(dd);  // frees everything, referenced or not
    dd = nullptr;
    outs.clear();
  }
  long measure() { return size = Cudd_SharingSize(outs.data(), (int)outs.size()); }
  std::vector<int> order() const {
    int n = Cudd_ReadSize(dd);
    std::vector<int> ord(n);
    for (int l = 0; l < n; ++l) ord[l] = Cudd_ReadInvPerm(dd, l);
    return ord;
  }
};

// Memory guard for shared machines: CUDD calls this whenever it needs a new block of nodes (and
// during reordering); when the machine's MemAvailable drops below --min-free-mb the current
// operation is terminated (reported as limit "vmmem") instead of risking a system OOM kill.
long g_min_free_kb = 0;
bool g_vm_low = false;  // set once a guard fired in the current module
int g_vm_retries = 0;   // builds repeated because the guard fired

long mem_available_kb() {
  std::FILE* f = std::fopen("/proc/meminfo", "r");
  if (!f) return LONG_MAX;
  char line[256];
  long kb = LONG_MAX;
  while (std::fgets(line, sizeof line, f))
    if (std::sscanf(line, "MemAvailable: %ld kB", &kb) == 1) break;
  std::fclose(f);
  return kb;
}

int memory_guard(const void*) {
  static double last = 0;
  static bool low = false;
  double t = now();
  if (t - last > 0.1) {
    last = t;
    low = mem_available_kb() < g_min_free_kb;
  }
  if (low) g_vm_low = true;
  return low ? 1 : 0;
}

DdManager* new_manager(int n, const Options& opt) {
  size_t mem = (size_t)(opt.mem_gb * 1024.0 * 1024.0 * 1024.0);
  DdManager* dd = Cudd_Init(n, 0, CUDD_UNIQUE_SLOTS, CUDD_CACHE_SLOTS, mem);
  if (!dd) die("Cudd_Init failed");
  Cudd_SetMaxLive(dd, (unsigned)std::min<long>(opt.max_live, UINT_MAX));
  Cudd_SetMaxMemory(dd, mem);
  Cudd_AutodynDisable(dd);
  Cudd_SetSiftMaxVar(dd, std::max(n, 1));  // default 1000 would leave big modules partly unsifted
  Cudd_SetSiftMaxSwap(dd, INT_MAX);        // bounded by the time limit instead
  if (opt.min_free_mb > 0) {
    g_min_free_kb = opt.min_free_mb * 1024;
    Cudd_RegisterTerminationCallback(dd, memory_guard, nullptr);
  }
  return dd;
}

// Time limit for the next phase. CUDD's sifting compares (elapsed + accumulated reordering
// time) with the limit, so the accumulated reordering time is added.
void set_phase_time(DdManager* dd, double secs) {
  Cudd_ResetStartTime(dd);
  Cudd_SetTimeLimit(dd, (unsigned long)(secs * 1000.0) + (unsigned long)Cudd_ReadReorderingTime(dd));
}

// Build all outputs of m in a fresh manager with the given order (top first).
// dyn: enable dynamic reordering (SIFT) during the build.
std::unique_ptr<Built> build(const Module& m, const std::vector<int>& order, bool dyn,
                             double time_cap, const Options& opt) {
  auto b = std::make_unique<Built>();
  double t0 = now();
  DdManager* dd = b->dd = new_manager(m.n, opt);
  std::vector<int> perm(order);
  if (m.n > 0 && !Cudd_ShuffleHeap(dd, perm.data())) die("Cudd_ShuffleHeap failed");
  if (dyn) Cudd_AutodynEnable(dd, CUDD_REORDER_SIFT);
  set_phase_time(dd, time_cap);

  // last use of each gate (index of the consuming gate; g = output / never freed)
  std::vector<int> last(m.g, -1);
  for (int i = 0; i < m.g; ++i)
    for (long l : m.gates[i].lits)
      if ((l >> 1) >= m.n) last[(l >> 1) - m.n] = i;
  std::vector<char> is_out(m.g, 0);
  for (long l : m.outputs)
    if ((l >> 1) >= m.n) is_out[(l >> 1) - m.n] = 1;

  std::vector<DdNode*> G(m.g, nullptr);
  auto lit = [&](long l) -> DdNode* {
    long r = l >> 1;
    DdNode* x = r < m.n ? Cudd_bddIthVar(dd, (int)r) : G[r - m.n];
    if (!x) die("internal: gate used after free");
    return (l & 1) ? Cudd_Not(x) : x;
  };
  auto fail = [&]() {
    b->why = err_name(dd);
    b->size = -1;
    b->secs = now() - t0;
    b->release();
    return std::move(b);
  };
  for (int i = 0; i < m.g; ++i) {
    const Gate& gt = m.gates[i];
    DdNode* acc = nullptr;
    if (gt.type == "atleast") {
      int k = gt.k, cnt = (int)gt.lits.size();
      if (k <= 0) {
        acc = Cudd_ReadOne(dd);
        Cudd_Ref(acc);
      } else if (k > cnt) {
        acc = Cudd_ReadLogicZero(dd);
        Cudd_Ref(acc);
      } else {
        // dp[j] = "at least j of the arguments seen so far" (j = 0..k)
        std::vector<DdNode*> dp(k + 1);
        dp[0] = Cudd_ReadOne(dd);
        Cudd_Ref(dp[0]);
        for (int j = 1; j <= k; ++j) {
          dp[j] = Cudd_ReadLogicZero(dd);
          Cudd_Ref(dp[j]);
        }
        for (int t = 0; t < cnt; ++t) {
          DdNode* x = lit(gt.lits[t]);
          for (int j = std::min(k, t + 1); j >= 1; --j) {
            DdNode* r = Cudd_bddIte(dd, x, dp[j - 1], dp[j]);
            if (!r) return fail();
            Cudd_Ref(r);
            Cudd_RecursiveDeref(dd, dp[j]);
            dp[j] = r;
          }
        }
        acc = dp[k];
        for (int j = 0; j < k; ++j) Cudd_RecursiveDeref(dd, dp[j]);
      }
    } else {
      bool is_and = gt.type == "and";
      acc = is_and ? Cudd_ReadOne(dd) : Cudd_ReadLogicZero(dd);
      Cudd_Ref(acc);
      for (long l : gt.lits) {
        DdNode* x = lit(l);
        DdNode* r = is_and              ? Cudd_bddAnd(dd, acc, x)
                    : gt.type == "or" ? Cudd_bddOr(dd, acc, x)
                                      : Cudd_bddXor(dd, acc, x);
        if (!r) return fail();
        Cudd_Ref(r);
        Cudd_RecursiveDeref(dd, acc);
        acc = r;
      }
    }
    G[i] = acc;
    // free children whose last consumer is this gate
    std::set<long> kids;
    for (long l : gt.lits)
      if ((l >> 1) >= m.n) kids.insert((l >> 1) - m.n);
    for (long c : kids)
      if (last[c] == i && !is_out[c]) {
        Cudd_RecursiveDeref(dd, G[c]);
        G[c] = nullptr;
      }
    if (last[i] < 0 && !is_out[i]) {  // dangling gate
      Cudd_RecursiveDeref(dd, G[i]);
      G[i] = nullptr;
    }
  }
  for (long l : m.outputs) {
    DdNode* x = lit(l);
    Cudd_Ref(x);
    b->outs.push_back(x);
  }
  for (int i = 0; i < m.g; ++i)
    if (G[i]) Cudd_RecursiveDeref(dd, G[i]);
  Cudd_AutodynDisable(dd);
  Cudd_UnsetTimeLimit(dd);
  b->secs = now() - t0;
  b->measure();
  return b;
}

// One explicit reordering pass; returns false if CUDD reported failure (order stays valid).
bool reorder(Built& b, Cudd_ReorderingType method, double time_cap) {
  set_phase_time(b.dd, time_cap);
  int ok = Cudd_ReduceHeap(b.dd, method, 0);
  Cudd_UnsetTimeLimit(b.dd);
  Cudd_ClearErrorCode(b.dd);
  b.measure();
  return ok != 0;
}

std::string fmt_size(long s) { return s < 0 ? "limit" : std::to_string(s); }

// ---------------------------------------------------------------- per-module experiment

struct Best {
  long size = -1;
  std::string method;
  std::vector<int> order;
  void offer(long s, const std::string& meth, const Built& b) {
    if (s >= 0 && (size < 0 || s < size)) {
      size = s;
      method = meth;
      order = b.order();
    }
  }
};

std::vector<int> random_order(const Module& m, const Options& opt, int r) {
  // restart r uses the (r+1)-th order drawn from a generator seeded by (seed, tree, module)
  std::mt19937_64 rng(opt.seed * 1000003ULL + std::hash<std::string>{}(m.tree) * 31ULL +
                      (unsigned long)m.index);
  std::vector<int> ord;
  for (int t = 0; t <= r; ++t) {
    ord.resize(m.n);
    for (int i = 0; i < m.n; ++i) ord[i] = i;
    for (int i = m.n - 1; i > 0; --i) {  // explicit Fisher-Yates: portable/deterministic
      int j = (int)(rng() % (unsigned long long)(i + 1));
      std::swap(ord[i], ord[j]);
    }
  }
  return ord;
}

// Reordering passes on a built manager: sifting to convergence, then (while cheap) symmetric and
// group sifting to convergence, one after the other; labels are cumulative (static1+sift+symm).
template <class Log, class Cap, class Left>
void run_passes(Built& b, const std::string& prefix, const Options& opt, Best& best, Log log,
                Cap cap, Left left) {
  struct P {
    Cudd_ReorderingType t;
    const char* name;
    bool on;
  } ps[] = {{CUDD_REORDER_SIFT_CONVERGE, "sift", true},
            {CUDD_REORDER_SYMM_SIFT_CONV, "symm", opt.symm},
            {CUDD_REORDER_GROUP_SIFT_CONV, "group", opt.group}};
  std::string label = prefix;
  double last = 0;
  for (auto& p : ps) {
    if (!p.on || left() <= 0) continue;
    if (p.t != CUDD_REORDER_SIFT_CONVERGE && last > opt.cheap) {
      log(std::string("skip ") + p.name + " (previous pass not cheap)");
      break;
    }
    double t = now();
    bool ok = reorder(b, p.t, cap(opt.sift_time));
    last = now() - t;
    label += std::string("+") + p.name;
    log(label + ": " + std::to_string(b.size) + (ok ? "" : " (reorder failed)") + " in " +
        std::to_string(last) + "s");
    best.offer(b.size, label, b);
  }
}

// --phase static:K | sift:K | dyn:K | rand:R  (one step of the experiment, see driver.py)
//   static:K  build portfolio order K, reordering off
//   sift:K    build order K statically, then the reordering passes
//   dyn:K     build from order K with dynamic sifting, then the passes
//   rand:R    build from random order R with dynamic sifting, then the passes
// Output: PHASE tree pass module phase best_size best_method seconds limit_reason
template <class GB, class Log, class Cap, class Left>
void run_phase(const Module& m, const Options& opt, std::ofstream* orders_out, GB guarded_build,
               Log log, Cap cap, Left left) {
  double t0 = now();
  auto colon = opt.phase.find(':');
  if (colon == std::string::npos) die("bad --phase " + opt.phase);
  std::string kind = opt.phase.substr(0, colon);
  int k = std::stoi(opt.phase.substr(colon + 1));
  if (kind != "rand" && (k < 0 || k >= (int)m.orders.size())) die("bad --phase index");
  Best best;
  std::string why;
  std::unique_ptr<Built> b;
  if (kind == "static" || kind == "sift") {
    b = guarded_build(m.orders[k], false);
    log("static order " + std::to_string(k) + ": " + fmt_size(b->size) +
        (b->why.empty() ? "" : "(" + b->why + ")") + " in " + std::to_string(b->secs) + "s");
    why = b->why;
    if (b->size >= 0) {
      best.offer(b->size, "static" + std::to_string(k), *b);
      if (kind == "sift") run_passes(*b, "static" + std::to_string(k), opt, best, log, cap, left);
    }
  } else if (kind == "dyn" || kind == "rand") {
    std::string name = kind == "dyn" ? "dyn_order" + std::to_string(k) : "rand" + std::to_string(k);
    b = guarded_build(kind == "dyn" ? m.orders[k] : random_order(m, opt, k), true);
    log(name + " (autodyn sift): " + fmt_size(b->size) + (b->why.empty() ? "" : "(" + b->why + ")") +
        " in " + std::to_string(b->secs) + "s");
    why = b->why;
    if (b->size >= 0) {
      best.offer(b->size, name, *b);
      run_passes(*b, name, opt, best, log, cap, left);
    }
  } else {
    die("bad --phase " + opt.phase);
  }
  b.reset();
  std::printf("PHASE\t%s\t%d\t%d\t%s\t%s\t%s\t%.1f\t%s\n", m.tree.c_str(), m.pass, m.index,
              opt.phase.c_str(), fmt_size(best.size).c_str(),
              best.method.empty() ? "-" : best.method.c_str(), now() - t0,
              why.empty() ? "-" : why.c_str());
  std::fflush(stdout);
  if (orders_out && best.size >= 0) {
    *orders_out << m.tree << "\t" << m.pass << "\t" << m.index << "\t" << best.size << "\t"
                << best.method << "\t";
    for (size_t i = 0; i < best.order.size(); ++i) *orders_out << (i ? " " : "") << best.order[i];
    *orders_out << "\n";
    orders_out->flush();
  }
}

void run_module(const Module& m, const Options& opt, std::ofstream* orders_out,
                std::string extra_note) {
  double t0 = now();
  double waited = 0;  // time spent waiting for the machine's memory (not charged to the budget)
  auto left = [&]() { return opt.budget + waited - (now() - t0); };
  // Before a build: wait until MemAvailable >= min-free + the per-manager memory cap.
  auto wait_memory = [&]() {
    if (opt.min_free_mb <= 0) return;
    long need = (opt.min_free_mb + (long)(opt.mem_gb * 1024)) * 1024;
    double w0 = now();
    while (mem_available_kb() < need && now() - w0 < 1800) {
      struct timespec ts = {2, 0};
      nanosleep(&ts, nullptr);
    }
    waited += now() - w0;
  };
  // A build terminated by the memory guard says nothing about the module: retry it (up to 5x).
  auto guarded_build = [&](const std::vector<int>& ord, bool dyn) {
    std::unique_ptr<Built> b;
    for (int attempt = 0; attempt < 6; ++attempt) {
      wait_memory();
      b = build(m, ord, dyn, std::max(1.0, std::min(opt.build_time, left())), opt);
      if (b->why != "vmmem") break;
      g_vm_retries++;
    }
    return b;
  };
  auto cap = [&](double c) { return std::max(1.0, std::min(c, left())); };
  auto log = [&](const std::string& s) {
    std::fprintf(stderr, "[%s %s n=%d %.0fs] %s\n", m.tree.c_str(), m.id().c_str(), m.n, now() - t0,
                 s.c_str());
  };
  std::vector<std::string> notes;
  if (!extra_note.empty()) notes.push_back(extra_note);
  Best best;

  int K = (int)m.orders.size();
  if (!opt.phase.empty()) {  // --phase: run a single step, print a PHASE row (see driver.py)
    run_phase(m, opt, orders_out, guarded_build, log, cap, left);
    return;
  }
  // 1. static portfolio orders (identical orders are built once)
  std::vector<long> stat(3, -2);  // -2 = not present
  std::vector<std::string> stat_why(3);
  std::unique_ptr<Built> keep;  // manager of the best static result
  for (int k = 0; k < K; ++k) {
    int dup = -1;
    for (int j = 0; j < k; ++j)
      if (m.orders[j] == m.orders[k]) dup = j;
    if (dup >= 0) {
      stat[k] = stat[dup];
      stat_why[k] = stat_why[dup];
      continue;
    }
    if (left() <= 0) {
      stat[k] = -1;
      stat_why[k] = "budget";
      continue;
    }
    auto b = guarded_build(m.orders[k], false);
    stat[k] = b->size;
    stat_why[k] = b->why;
    log("static order " + std::to_string(k) + ": " + fmt_size(b->size) +
        (b->why.empty() ? "" : "(" + b->why + ")") + " in " + std::to_string(b->secs) + "s");
    if (b->size >= 0) {
      if (!keep || b->size < keep->size) {
        best.offer(b->size, "static" + std::to_string(k), *b);
        keep = std::move(b);
      }
    }
  }
  for (int k = 0; k < K && k < 3; ++k)
    if (stat[k] == -1) notes.push_back("o" + std::to_string(k) + ":" + stat_why[k]);
  long min_static = -1;
  for (int k = 0; k < K && k < 3; ++k)
    if (stat[k] >= 0 && (min_static < 0 || stat[k] < min_static)) min_static = stat[k];
  std::string diff = "-";
  if (m.status == "ok" && m.chosen < K && stat[m.chosen] >= 0)
    diff = std::to_string(stat[m.chosen] - m.circuit);

  // 2. improved orders
  auto passes = [&](Built& b, const std::string& prefix) {
    run_passes(b, prefix, opt, best, log, cap, left);
  };
  if (opt.static_only) keep.reset();
  if (keep) {
    passes(*keep, best.method);
    keep.reset();
  }
  auto dyn_try = [&](const std::vector<int>& ord, const std::string& name) {
    if (left() <= 0) return;
    auto b = guarded_build(ord, true);
    log(name + " (autodyn sift): " + fmt_size(b->size) + (b->why.empty() ? "" : "(" + b->why + ")") +
        " in " + std::to_string(b->secs) + "s");
    if (b->size < 0) return;
    long before = best.size;
    best.offer(b->size, name, *b);
    // sift only promising starting points (within 2x of the best so far)
    if (before < 0 || b->size <= 2 * before) passes(*b, name);
  };
  if (min_static < 0 && !opt.static_only) {  // every static order hit a cap: dynamic builds from the portfolio
    for (int k = 0; k < K; ++k) {
      bool dup = false;
      for (int j = 0; j < k; ++j) dup |= m.orders[j] == m.orders[k];
      if (!dup) dyn_try(m.orders[k], "dyn_order" + std::to_string(k));
    }
  }
  for (int r = 0; r < (opt.static_only ? 0 : opt.restarts); ++r) dyn_try(random_order(m, opt, r), "rand" + std::to_string(r));
  if (left() <= 0) notes.push_back("budget_exhausted");

  std::string headroom = "-";
  if (best.size > 0) {
    if (min_static >= 0) {
      char buf[64];
      std::snprintf(buf, sizeof buf, "%.3f", (double)min_static / (double)best.size);
      headroom = buf;
    } else {
      headroom = "inf";
    }
  } else {
    headroom = "limit";
  }
  // vmmem_guard: some phase still ended by the memory guard (result environment-limited);
  // vm_retries: builds that were repeated after the guard fired (results unaffected)
  bool guarded = false;
  for (int k = 0; k < K && k < 3; ++k) guarded |= stat_why[k] == "vmmem";
  if (guarded || (g_vm_low && best.size < 0)) notes.push_back("vmmem_guard");
  if (g_vm_retries) notes.push_back("vm_retries:" + std::to_string(g_vm_retries));
  if (waited > 1) notes.push_back("mem_wait:" + std::to_string((int)waited) + "s");
  g_vm_low = false;
  g_vm_retries = 0;
  std::string note;
  for (auto& s : notes) note += (note.empty() ? "" : ",") + s;
  if (note.empty()) note = "-";
  std::printf("%s\t%d\t%d\t%d\t%d\t%s\t%d\t%ld\t%s\t%s\t%s\t%s\t%s\t%s\t%.1f\t%s\t%s\n",
              m.tree.c_str(), m.pass, m.index, m.n, m.g, m.status.c_str(), m.chosen, m.circuit,
              K > 0 ? fmt_size(stat[0]).c_str() : "-", K > 1 ? fmt_size(stat[1]).c_str() : "-",
              K > 2 ? fmt_size(stat[2]).c_str() : "-", fmt_size(best.size).c_str(),
              best.method.empty() ? "-" : best.method.c_str(), headroom.c_str(), now() - t0,
              diff.c_str(), note.c_str());
  std::fflush(stdout);
  if (orders_out && best.size >= 0) {
    *orders_out << m.tree << "\t" << m.pass << "\t" << m.index << "\t" << best.size << "\t" << best.method << "\t";
    for (size_t i = 0; i < best.order.size(); ++i) *orders_out << (i ? " " : "") << best.order[i];
    *orders_out << "\n";
    orders_out->flush();
  }
}

void usage() {
  std::fprintf(stderr,
               "usage: headroom [options] DUMP.txt...\n"
               "selection (union; default: all complete modules):\n"
               "  --min-inputs N      modules with inputs >= N\n"
               "  --largest circuit|peak  the largest module per tree by fta circuit (or peak)\n"
               "  --failed            failed modules of the last fta attempt and of attempts 2/3\n"
               "                      (full 50M budget); --failed-all: also attempt-1 (256K) ones\n"
               "  --pass P --module I restrict to fta compile pass P / module index I\n"
               "                      (selection and de-duplication are applied first)\n"
               "  --list              print selected modules and exit\n"
               "caps:\n"
               "  --max-live N        live-node cap per build (default 30000000)\n"
               "  --mem-gb X          hard memory cap per manager in GiB (default 2)\n"
               "  --build-time S      CPU seconds per build (default 120)\n"
               "  --sift-time S       CPU seconds per reordering pass (default 180)\n"
               "  --cheap S           run symm/group sifting only if the previous pass took < S (60)\n"
               "  --min-free-mb M     stop a phase (limit 'vmmem') when the machine's MemAvailable < M\n"
               "  --budget S          wall seconds per module (default 900)\n"
               "improvement:\n"
               "  --restarts R        random-restart orders (default 5)\n"
               "  --seed S            RNG seed (default 1)\n"
               "  --no-symm / --no-group  skip symmetric / group sifting passes\n"
               "  --static-only       only build the portfolio orders (sanity check)\n"
               "  --phase P           run one step: static:K, sift:K, dyn:K or rand:R (driver.py)\n"
               "output:\n"
               "  --orders FILE       append best orders (tree, module, size, method, order)\n"
               "  --no-header         omit the TSV header\n");
  std::exit(2);
}

}  // namespace

int main(int argc, char** argv) {
  Options opt;
  std::vector<std::string> files;
  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    auto val = [&]() -> std::string {
      if (i + 1 >= argc) usage();
      return argv[++i];
    };
    if (a == "--min-inputs") opt.min_inputs = std::stoi(val());
    else if (a == "--largest") opt.largest = val();
    else if (a == "--failed") opt.failed = true;
    else if (a == "--failed-all") opt.failed = opt.failed_all = true;
    else if (a == "--pass") opt.only_pass = std::stoi(val());
    else if (a == "--module") opt.only_module = std::stoi(val());
    else if (a == "--list") opt.list = true;
    else if (a == "--max-live") opt.max_live = std::stol(val());
    else if (a == "--mem-gb") opt.mem_gb = std::stod(val());
    else if (a == "--min-free-mb") opt.min_free_mb = std::stol(val());
    else if (a == "--build-time") opt.build_time = std::stod(val());
    else if (a == "--sift-time") opt.sift_time = std::stod(val());
    else if (a == "--cheap") opt.cheap = std::stod(val());
    else if (a == "--budget") opt.budget = std::stod(val());
    else if (a == "--restarts") opt.restarts = std::stoi(val());
    else if (a == "--seed") opt.seed = std::stoul(val());
    else if (a == "--no-symm") opt.symm = false;
    else if (a == "--static-only") opt.static_only = true;
    else if (a == "--phase") opt.phase = val();
    else if (a == "--no-group") opt.group = false;
    else if (a == "--orders") opt.orders_out = val();
    else if (a == "--no-header") opt.header = false;
    else if (a.size() > 1 && a[0] == '-') usage();
    else files.push_back(a);
  }
  if (files.empty()) usage();
  if (!opt.largest.empty() && opt.largest != "circuit" && opt.largest != "peak") usage();

  std::unique_ptr<std::ofstream> orders_out;
  if (!opt.orders_out.empty()) {
    orders_out = std::make_unique<std::ofstream>(opt.orders_out, std::ios::app);
    if (!*orders_out) die("cannot open " + opt.orders_out);
  }
  if (opt.header && !opt.list && opt.phase.empty())
    std::printf(
        "tree\tpass\tmodule\tinputs\tgates\tfta_status\tfta_chosen\tfta_circuit\tcudd_order0\tcudd_"
        "order1\tcudd_order2\tbest_size\tbest_method\theadroom\tseconds\tchosen_minus_fta\tnotes\n");

  for (auto& f : files) {
    auto mods = parse(f);
    // fta appends one block of modules per compile attempt ("pass"): 1 = no P9 rewriting with a
    // 256K-node budget, 2 = P9 with the full budget, 3 = no P9 with the full budget.
    // --largest looks at the ok modules of the last pass (the one fta's result comes from).
    std::vector<char> sel(mods.size(), 0);
    bool any = opt.min_inputs >= 0 || !opt.largest.empty() || opt.failed;
    int last_pass = 0;
    for (auto& m : mods)
      if (m.complete) last_pass = std::max(last_pass, m.pass);
    int big = -1;
    for (size_t i = 0; i < mods.size(); ++i) {
      const Module& m = mods[i];
      if (!m.complete) continue;
      if (!any) sel[i] = 1;
      if (opt.min_inputs >= 0 && m.n >= opt.min_inputs) sel[i] = 1;
      // failed modules of the attempt fta's result comes from (the last one) and of the
      // full-budget attempts 2/3; attempt-1 failures (256K budget) only with --failed-all
      if (opt.failed && m.status == "failed" && (m.pass == last_pass || m.pass >= 2 || opt.failed_all))
        sel[i] = 1;
      if (!opt.largest.empty() && m.status == "ok" && m.pass == last_pass) {
        auto key = [&](const Module& x) {
          return std::make_pair(opt.largest == "peak" ? x.peak : x.circuit, (long)x.n);
        };
        if (big < 0 || key(m) > key(mods[big])) big = (int)i;
      }
    }
    if (big >= 0) sel[big] = 1;
    // de-duplicate identical selected modules (e.g. pass 1 and pass 3 share the PDAG): keep the
    // latest pass, note the others
    std::map<std::string, int> keep;  // signature -> index of kept module
    std::vector<std::string> dup_note(mods.size());
    for (size_t i = 0; i < mods.size(); ++i) {
      if (!sel[i]) continue;
      auto sig = mods[i].signature();
      auto it = keep.find(sig);
      if (it != keep.end()) {
        int j = it->second;
        dup_note[i] = dup_note[j].empty() ? "same_as:" + mods[j].id() + "(" + mods[j].status + ")"
                                          : dup_note[j] + "+" + mods[j].id() + "(" + mods[j].status + ")";
        sel[j] = 0;
      }
      keep[sig] = (int)i;
    }
    for (size_t i = 0; i < mods.size(); ++i) {
      if (!sel[i]) continue;
      if (opt.only_pass >= 0 && mods[i].pass != opt.only_pass) continue;
      if (opt.only_module >= 0 && mods[i].index != opt.only_module) continue;
      if (opt.list) {
        // canon: for each portfolio order, the index of the first identical order
        std::string canon;
        for (size_t k = 0; k < mods[i].orders.size(); ++k) {
          size_t j = 0;
          while (mods[i].orders[j] != mods[i].orders[k]) ++j;
          canon += (k ? "," : "") + std::to_string(j);
        }
        std::printf("%s\t%d\t%d\t%d\t%d\t%s\t%d\t%ld\t%s\t%s\n", f.c_str(), mods[i].pass,
                    mods[i].index, mods[i].n, mods[i].g, mods[i].status.c_str(), mods[i].chosen,
                    mods[i].circuit, canon.empty() ? "-" : canon.c_str(),
                    dup_note[i].empty() ? "-" : dup_note[i].c_str());
        continue;
      }
      run_module(mods[i], opt, orders_out.get(), dup_note[i]);
    }
  }
  return 0;
}
