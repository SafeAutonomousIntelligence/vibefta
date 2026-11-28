#!/bin/bash
# bench/orderstudy/discovery/run_eval.sh IN.txt.gz OUT_PREFIX [ordereval options...]
# One container per core (CORES, default "5 6 7"), 3 GB each, image fta-dev-next; compiles bin/ordereval first.
# Paths relative to the worktree root. Output OUT_PREFIX.<shard>.jsonl, then OUT_PREFIX.jsonl.gz.
set -e
HERE=$(cd "$(dirname "$0")/../../.." && pwd)
SRC=$1
PREFIX=$2
shift 2
CORES=(${CORES:-5 6 7})
N=${#CORES[@]}
docker run --rm --cpuset-cpus "${CORES[0]}" --memory 3g -v "$HERE":/work -w /work ${IMAGE:-fta-dev-next} \
  bash -c "mkdir -p bench/orderstudy/discovery/bin && g++ -O2 -std=c++17 -Wall -Icore/include bench/orderstudy/discovery/ordereval.cpp core/src/bdd.cpp -o bench/orderstudy/discovery/bin/ordereval"
pids=()
for i in $(seq 0 $((N - 1))); do
  docker run --rm --cpuset-cpus "${CORES[$i]}" --memory 3g -v "$HERE":/work -w /work ${IMAGE:-fta-dev-next} \
    python3 bench/orderstudy/discovery/eval_shard.py "$SRC" "$PREFIX" "$i/$N" "$@" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait $p; done
cat "$HERE/$PREFIX".[0-9]*.jsonl | gzip -9 > "$HERE/$PREFIX.jsonl.gz"
echo "evaluated $SRC"
