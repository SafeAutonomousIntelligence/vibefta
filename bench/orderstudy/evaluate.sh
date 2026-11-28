#!/bin/bash
# Evaluation of the distinct modules: bench/orderstudy/evaluate.sh MODULES.txt.gz OUT_PREFIX [ordereval options...]
#   e.g. bench/orderstudy/evaluate.sh bench/orderstudy/results/modules.txt.gz bench/orderstudy/results/eval --sift --exact 16
# One container per core (CORES, default "4 5 6 7"), 3 GB each; compiles bin/ordereval first (fta-dev-next).
# Output: OUT_PREFIX.<shard>.jsonl per shard, then OUT_PREFIX.jsonl.gz (all shards).
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
SRC=$1
PREFIX=$2
shift 2
CORES=(${CORES:-4 5 6 7})
N=${#CORES[@]}
docker run --rm --cpuset-cpus "${CORES[0]}" --memory 3g -v "$HERE":/work -w /work ${IMAGE:-fta-dev-next} \
  bash -c "mkdir -p bench/orderstudy/bin && g++ -O2 -std=c++17 -Wall -Icore/include bench/orderstudy/ordereval.cpp core/src/bdd.cpp -o bench/orderstudy/bin/ordereval"
pids=()
for i in $(seq 0 $((N - 1))); do
  docker run --rm --cpuset-cpus "${CORES[$i]}" --memory 3g -v "$HERE":/work -w /work ${IMAGE:-fta-dev-next} \
    python3 bench/orderstudy/eval_shard.py "$SRC" "$PREFIX" "$i/$N" "$@" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait $p; done
cat "$HERE/$PREFIX".[0-9]*.jsonl | gzip -9 > "$HERE/$PREFIX.jsonl.gz"
echo "evaluated $SRC"
