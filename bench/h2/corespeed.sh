#!/bin/bash
# Phase 2H: speed of Docker's CPUs 0-9 (M1 Pro host: 8 performance + 2 efficiency cores).
#   bench/h2/corespeed.sh MODE OUT [TREE] [REPS]
# MODE seq: one container at a time, pinned to CPU c (c = 0..9), REPS runs of TREE each (machine otherwise idle).
# MODE par: one container per CPU of CPUS (default "0 1 2 3 4 5 6 7 8 9") at once, REPS runs each (a loaded run).
# Output lines: "cpu <c> rep <r> ms <timingMs.analysis>" (p0, default options, --mission 1).
HERE=$(cd "$(dirname "$0")/../.." && pwd)
MODE=$1; OUT=$2; TREE=${3:-tests/models/aralia/cea9601.xml}; REPS=${4:-5}
one() {
  docker run --rm --cpuset-cpus "$1" --memory 3g -v "$HERE":/work \
    -v "${MAIN:-$PWD}/benchmarks/external":/work/benchmarks/external:ro -w /work ${IMAGE:-fta-dev-next} bash -c '
for r in $(seq 1 '"$REPS"'); do
  ms=$(bench/p2/bin/main analyze '"$TREE"' --mission 1 | python3 -c "import json,sys; print(json.load(sys.stdin)[\"timingMs\"][\"analysis\"])")
  echo "cpu '"$1"' rep $r ms $ms"
done'
}
: > "$OUT"
if [ "$MODE" = seq ]; then
  for c in 0 1 2 3 4 5 6 7 8 9; do one $c >> "$OUT"; done
else
  for c in ${CPUS:-0 1 2 3 4 5 6 7 8 9}; do one $c > "$OUT.$c" & done
  wait
  cat "$OUT".[0-9] >> "$OUT"; rm -f "$OUT".[0-9]
fi
