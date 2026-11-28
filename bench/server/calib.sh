#!/bin/bash
# Timing-noise calibration on the server (run there, in ~/fta). Default binary (p0), --mission 1, cold process
# per run; compute time = timingMs.analysis. Each container is pinned to ONE logical CPU (--cpuset-cpus), 3 GB.
#   bench/server/calib.sh OUT TREE REPS CPUS...
# One container per CPU in CPUS, all started at once; each runs TREE REPS times back to back.
# Output lines (appended to OUT): "<label> cpu <c> rep <r> ms <analysis ms>", label = $LABEL (default n<#CPUS>).
# Layout (lscpu -e): physical core k = logical CPUs k and k+16; cores 0-7 = CCD0, 8-15 = CCD1 (own L3 each).
# The load snapshot before the run goes to OUT.load.
cd "$(dirname "$0")/../.."
OUT=$1; TREE=$2; REPS=$3; shift 3
LABEL=${LABEL:-n$#}
bash bench/server/loadlog.sh snapshot >> "$OUT.load"
one() {
  docker run --rm --user "$(id -u):$(id -g)" --cpuset-cpus "$1" --memory "${MEM:-3g}" --memory-swap "${MEM:-3g}" -v "$PWD":/work -w /work \
    ${IMAGE:-fta-dev-next} bash -c '
for r in $(seq 1 '"$REPS"'); do
  ms=$('"${BIN:-bench/p2/bin/main}"' analyze '"$TREE"' --mission 1 | python3 -c "import json,sys; print(json.load(sys.stdin)[\"timingMs\"][\"analysis\"])")
  echo "'"$LABEL"' cpu '"$1"' rep $r ms $ms"
done'
}
tmp=$(mktemp -d)
for c in "$@"; do one "$c" > "$tmp/$c" & done
wait
cat "$tmp"/* >> "$OUT"
rm -rf "$tmp"
