// Phase B6: VibeFTA's Sloan-based module-local orders on order-study module records (FTA_DUMP_STUDY
// format, bench/orderstudy-heldout/README.md), for the exactness check against the Python reference
// (bench/b6/ordercheck.py) and for the cost of computing the orders.
//   ordercheck [work] < records.txt
// Output per module: "key <key> n <inputs> g <gates>", then "order <name> <us> <perm>" for sloan, rsloan
// and rsloan-span. <us> = mean µs per computation (steady_clock; the computation is repeated
// max(1, work / (inputs + gates)) times; the module graph is built once and not timed).
// Build: g++ -O2 -std=c++20 -Icore/include -Icore/src bench/b6/ordercheck.cpp core/src/pdag_order.cpp
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

#include "pdag_order.hpp"

using namespace vibefta;

int main(int argc, char** argv) {
  const double work = argc > 1 ? std::stod(argv[1]) : 0;
  std::string line, key;
  long n = 0;
  order::ModuleGraph mg;
  using O = PdagOptions::Order;
  const std::vector<O> orders{O::Sloan, O::RSloan, O::RSloanSpan};
  while (std::getline(std::cin, line)) {
    std::istringstream is(line);
    std::string t;
    is >> t;
    if (t == "key") {
      is >> key;
      mg = order::ModuleGraph{};
    } else if (t == "module") {
      std::string a, b, w;
      is >> a >> b >> w >> n;
      mg.n_inputs = (uint32_t)n;
    } else if (t == "gate") {
      std::string op;
      long k = 0, cnt = 0;
      is >> op >> k >> cnt;
      std::vector<uint32_t> args;
      for (long i = 0; i < cnt; ++i) {
        long l = 0;
        is >> l;
        if (l >= 0) args.push_back((uint32_t)(l >> 1));
      }
      mg.args.push_back(std::move(args));
    } else if (t == "output") {
      long l = 0;
      is >> l;
      mg.outputs.push_back((uint32_t)(l >> 1));
    } else if (t == "end") {
      std::printf("key %s n %ld g %zu\n", key.c_str(), n, mg.args.size());
      const size_t size = (size_t)n + mg.args.size();
      const long r = work > 0 ? std::max<long>(1, (long)(work / (double)std::max<size_t>(size, 1))) : 1;
      for (O o : orders) {
        std::vector<uint32_t> p;
        const auto t0 = std::chrono::steady_clock::now();
        for (long k = 0; k < r; ++k) p = order::compute(o, mg);
        const double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count() / r;
        std::printf("order %s %.3f", PdagOptions::order_name(o), us);
        for (uint32_t x : p) std::printf(" %u", x);
        std::printf("\n");
      }
    }
  }
}
