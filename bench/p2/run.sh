#!/bin/bash
# Phase 2 A/B run: bench/p2/run.sh CONFIGS.json [SAMPLE.tsv]
#   CONFIGS.json  list of {"name", "bin", "env", "args"} (bench/p2/ab.py); run interleaved tree by tree;
#                 results in bench/results/p2-runs/<name>.jsonl
#   bin           path inside the container: /work/... (this checkout) or /bin0/<snapshot> (MAIN's bench/bin)
# One container per core (CORES, default "4 5 6"), 3 GB each, the sample split into balanced shards.
# Data (benchmarks/external, bench/converted, bench/bin) come read-only from MAIN (default: the main checkout).
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
MAIN=${MAIN:-$PWD}
CFG=$1
SAMPLE=${2:-bench/samples/phase2-dev.tsv}
CORES=(${CORES:-4 5 6})
N=${#CORES[@]}
mkdir -p "$HERE/bench/results/p2-runs"
pids=()
for i in $(seq 0 $((N - 1))); do
  docker run --rm --cpuset-cpus "${CORES[$i]}" --memory 3g -v "$HERE":/work \
    -v "$MAIN/benchmarks/external":/work/benchmarks/external:ro -v "$MAIN/bench/converted":/work/bench/converted:ro \
    -v "$MAIN/bench/bin":/bin0:ro -w /work ${IMAGE:-fta-dev-next} \
    python3 bench/p2/ab.py "$CFG" "$SAMPLE" "$i/$N" "${TIMEOUT:-60}" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait $p; done
for name in $(python3 -c "import json,sys; print(' '.join(c['name'] for c in json.load(open(sys.argv[1]))))" "$HERE/$CFG"); do
  cat "$HERE"/bench/results/p2-runs/$name.[0-9].jsonl > "$HERE/bench/results/p2-runs/$name.jsonl"
done
echo "finished $CFG"
