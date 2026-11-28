#!/bin/bash
# Evaluation of the distinct modules: bench/orderstudy-heldout/evaluate.sh MODULES.txt.gz OUT_PREFIX [ordereval options...]
#   e.g. bench/orderstudy-heldout/evaluate.sh bench/orderstudy-heldout/results/modules.txt.gz bench/orderstudy-heldout/results/sizes --sift --exact 16
# Copy of bench/orderstudy/evaluate.sh (c19edab) with the paths of this folder. ordereval is compiled against the
# BDD package of c19edab (EVALCORE, exported once with git archive, see README), as for the development dataset.
# One container per core (CORES, default "8 9 1 2 3 4"), 3 GB each; compiles bin/ordereval first (fta-dev-next).
# Output: OUT_PREFIX.<shard>.jsonl per shard, then OUT_PREFIX.jsonl.gz (all shards).
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
SRC=$1
PREFIX=$2
shift 2
EVALCORE=${EVALCORE:-bench/orderstudy-heldout/evalcore}
if [ ! -f "$HERE/$EVALCORE/core/src/bdd.cpp" ]; then
  echo "missing $EVALCORE: mkdir -p $EVALCORE && git archive c19edab core/include core/src/bdd.cpp | tar -x -C $EVALCORE"
  exit 1
fi
CORES=(${CORES:-8 9 1 2 3 4})
N=${#CORES[@]}
docker run --rm --cpuset-cpus "${CORES[0]}" --memory 3g -v "$HERE":/work -w /work ${IMAGE:-fta-dev-next} \
  bash -c "mkdir -p bench/orderstudy-heldout/bin && g++ -O2 -std=c++17 -Wall -I$EVALCORE/core/include bench/orderstudy-heldout/ordereval.cpp $EVALCORE/core/src/bdd.cpp -o bench/orderstudy-heldout/bin/ordereval"
pids=()
for i in $(seq 0 $((N - 1))); do
  docker run --rm --cpuset-cpus "${CORES[$i]}" --memory 3g -v "$HERE":/work -w /work ${IMAGE:-fta-dev-next} \
    python3 bench/orderstudy-heldout/eval_shard.py "$SRC" "$PREFIX" "$i/$N" "$@" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait $p; done
cat "$HERE/$PREFIX".[0-9]*.jsonl | gzip -9 > "$HERE/$PREFIX.jsonl.gz"
echo "evaluated $SRC"
