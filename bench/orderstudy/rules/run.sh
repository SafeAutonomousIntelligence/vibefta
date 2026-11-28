#!/bin/bash
# bench/orderstudy/rules/run.sh CONFIGS [RECORDS]: generates and builds the orders of CONFIGS on every module,
# one container per core (CORES, default "1 2 3 4"; 3 GB each, image fta-dev-next); output folder WORK (default
# work). Compiles bin/ordereval first if missing, from the dataset's sources (commit c19edab: ordereval.cpp and the
# BDD package, unpacked in data/c19).
set -e
cd "$(dirname "$0")"
CFG=$1
REC=${2:-data/devA.txt.gz}
CORES=(${CORES:-1 2 3 4})
N=${#CORES[@]}
WORK=${WORK:-work}
mkdir -p "$WORK" bin
if [ ! -x bin/ordereval ]; then
  docker run --rm --cpuset-cpus "${CORES[0]}" --memory 3g -v "$PWD":/work -w /work fta-dev-next \
    g++ -O2 -std=c++17 -Wall -Idata/c19/core/include data/c19/bench/orderstudy/ordereval.cpp data/c19/core/src/bdd.cpp -o bin/ordereval
fi
pids=()
for i in $(seq 0 $((N - 1))); do
  docker run --rm --cpuset-cpus "${CORES[$i]}" --memory 3g -e WORK="$WORK" -v "$PWD":/work -w /work fta-dev-next \
    python3 run.py "$REC" "$CFG" "$i/$N" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait $p; done
echo "done $CFG"
