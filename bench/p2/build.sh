#!/bin/bash
# Phase 2: build release in the dev image (cores 4-6, 3 GB) and keep a copy as bench/p2/bin/TAG
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$HERE/bench/p2/bin"
docker run --rm --cpuset-cpus "${CORES:-4-6}" --memory 3g -v "$HERE":/work -w /work ${IMAGE:-fta-dev-next} \
  bash -c "cmake --preset release >/dev/null && cmake --build --preset release 2>&1 | grep -iE 'error|warning|FAILED' ; cp build/release/vibefta bench/p2/bin/$1"
ls -la "$HERE/bench/p2/bin/$1"
