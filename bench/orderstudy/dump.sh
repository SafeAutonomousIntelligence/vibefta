#!/bin/bash
# Module dump of the five sets: bench/orderstudy/dump.sh SET [SET ...]
# One container per core (CORES, default "4 5 6 7"), 3 GB each; data read-only from MAIN (main checkout).
# Needs build/release/vibefta built in the fta-dev-next image (cmake --preset release).
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
MAIN=${MAIN:-$PWD}
CORES=(${CORES:-4 5 6 7})
N=${#CORES[@]}
for SET in "$@"; do
  pids=()
  for i in $(seq 0 $((N - 1))); do
    docker run --rm --cpuset-cpus "${CORES[$i]}" --memory 3g -v "$HERE":/work \
      -v "$MAIN/benchmarks/external":/work/benchmarks/external:ro -v "$MAIN/bench/converted":/work/bench/converted:ro \
      -w /work ${IMAGE:-fta-dev-next} python3 bench/orderstudy/dump_shard.py "$SET" "$i/$N" "${TIMEOUT:-60}" &
    pids+=($!)
  done
  for p in "${pids[@]}"; do wait $p; done
  echo "dumped $SET"
done
