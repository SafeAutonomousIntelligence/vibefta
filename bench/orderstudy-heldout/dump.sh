#!/bin/bash
# Module dump of the held-out Wang trees (trees.tsv): bench/orderstudy-heldout/dump.sh
# Copy of bench/orderstudy/dump.sh (c19edab) for this folder: one container per core (CORES, default "8 9 1 2 3 4"),
# 3 GB each, TIMEOUT s per tree (default 30); data read-only from MAIN (main checkout).
# Needs build/release/vibefta built in the fta-dev-next image (cmake --preset release).
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
MAIN=${MAIN:-$PWD}
CORES=(${CORES:-8 9 1 2 3 4})
N=${#CORES[@]}
pids=()
for i in $(seq 0 $((N - 1))); do
  docker run --rm --cpuset-cpus "${CORES[$i]}" --memory 3g -v "$HERE":/work \
    -v "$MAIN/benchmarks/external":/work/benchmarks/external:ro \
    -w /work ${IMAGE:-fta-dev-next} python3 bench/orderstudy-heldout/dump_shard.py "$i/$N" "${TIMEOUT:-30}" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait $p; done
echo "dumped"
