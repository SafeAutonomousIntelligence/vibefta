// Replay driver: VibeFTA's own BDD package (core/include/vibefta/bdd.hpp), used directly.
// docs/BDD_TRACES.md. Configs:
//   defaults  Bdd() as in VibeFTA (unique table from 2^16 slots, AND cache = slots/2, ITE cache =
//             slots/8, growing; GC when the arena reaches 1M nodes, then at 2x the live nodes)
//   equal     the same, failing ("memory") when arena + unique table + caches exceed mem_mb
//   tuned     and_div=<n> ite_div=<n> (cache sizes relative to the unique table)
#include "own_replay.hpp"

int main(int argc, char** argv) {
  replay::Args args(argc, argv);
  const replay::Trace t = replay::load(args.trace);
  replay::OwnConfig cfg;
  const std::string config = args.str("config", "defaults");
  std::string label = config;
  if (config == "equal") cfg.memory_cap = replay::memory_bytes(args);
  if (config == "tuned") {
    cfg.and_div = (uint32_t)args.num("and_div", 2);
    cfg.ite_div = (uint32_t)args.num("ite_div", 8);
    label += " and_div=" + std::to_string(cfg.and_div) + " ite_div=" + std::to_string(cfg.ite_div);
  }
  replay::Result res = replay::replay_own(t, cfg);
  res.config = label;
  replay::print(res, t);
  return res.ok ? 0 : 1;
}
