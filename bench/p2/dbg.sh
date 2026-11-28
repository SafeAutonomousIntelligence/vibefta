#!/bin/bash
# Phase 2F diagnostics: FTA_RACE_DEBUG output of one binary/policy on a list of trees (paths relative to the
# checkout), one container on core CORE: bench/p2/dbg.sh BIN POLICY OUT TREE...
# Per tree: "### path", the race/full lines, "RESULT probability compute-ms circuit-nodes".
HERE=$(cd "$(dirname "$0")/../.." && pwd)
MAIN=${MAIN:-$PWD}
BIN=$1; POL=$2; OUT=$3; shift 3
docker run --rm --cpuset-cpus "${CORE:-5}" --memory 3g -v "$HERE":/work \
  -v "$MAIN/benchmarks/external":/work/benchmarks/external:ro -v "$MAIN/bench/converted":/work/bench/converted:ro \
  -w /work ${DENV:-} -e FTA_RACE_DEBUG=1 -e FTA_RACE_POLICY="$POL" -e BIN="$BIN" -e TMO="${TIMEOUT:-90}" ${IMAGE:-fta-dev-next} bash -c '
for t in "$@"; do
  echo "### $t"
  timeout $TMO $BIN analyze "$t" --mission 1 2>&1 >/tmp/o.json | grep -E "^(race|full|oracle)"
  python3 bench/p2/dbgres.py /tmp/o.json
done' _ "$@" > "$OUT"
