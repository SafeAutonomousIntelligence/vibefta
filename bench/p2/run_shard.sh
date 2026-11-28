#!/bin/bash
# One shard of a Phase 2 A/B run (as bench/p2/run.sh, for starting shards as cores become free):
#   CORE=c bench/p2/run_shard.sh CONFIGS.json SAMPLE.tsv K/N
# Afterwards: cat bench/results/p2-runs/<name>.[0-9].jsonl > bench/results/p2-runs/<name>.jsonl
HERE=$(cd "$(dirname "$0")/../.." && pwd)
MAIN=${MAIN:-$PWD}
docker run --rm --cpuset-cpus "${CORE:-6}" --memory 3g -v "$HERE":/work \
  -v "$MAIN/benchmarks/external":/work/benchmarks/external:ro -v "$MAIN/bench/converted":/work/bench/converted:ro \
  -v "$MAIN/bench/bin":/bin0:ro -w /work ${IMAGE:-fta-dev-next} \
  python3 bench/p2/ab.py "$1" "$2" "$3" "${TIMEOUT:-60}"
