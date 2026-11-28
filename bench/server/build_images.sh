#!/bin/bash
# Build the x86 images for the final benchmark on the server (run there, in ~/fta):
#   bench/server/build_images.sh [NAME ...]      default: all below, in dependency order
# Only the images the final run needs (no engines/bddreplay/dftcalc/xsap/ganak images); no extra tags.
# Writes one line per image to bench/server/results/images.txt (name, build seconds, exit code, size, id)
# and the disk state after each build to bench/server/results/disk.txt (df -h /, docker system df).
# Never removes or prunes anything (shared machine; removal of our images is a separate step).
cd "$(dirname "$0")/../.."
OUT=bench/server/results/images.txt
mkdir -p bench/server/results bench/server/logs
declare -A SPEC=(
  [fta-dev-next]="docker/dev.Dockerfile docker"
  [fta-bench-scram]="docker/scram.Dockerfile docker"
  [fta-bench-scram-cpp]="docker/scram-cpp.Dockerfile docker"
  [fta-bench-praxis]="docker/praxis.Dockerfile docker"
  [fta-bench-coyan]="docker/coyan.Dockerfile docker"
  [fta-bench-storm-timed]="docker/storm-timed.Dockerfile bench/storm_timed"
  [fta-bench-coyan-d4]="docker/coyan-d4.Dockerfile docker"
  [fta-bench-xfta]="docker/xfta.Dockerfile docker"
)
ORDER=(fta-dev-next fta-bench-scram fta-bench-scram-cpp fta-bench-praxis fta-bench-coyan fta-bench-storm-timed
       fta-bench-coyan-d4 fta-bench-xfta)
[ $# -gt 0 ] && ORDER=("$@")
for name in "${ORDER[@]}"; do
  set -- ${SPEC[$name]}
  t0=$(date +%s)
  docker build --progress=plain -f "$1" -t "$name" "$2" > "bench/server/logs/build-$name.log" 2>&1
  rc=$?
  t=$(( $(date +%s) - t0 ))
  gzip -f "bench/server/logs/build-$name.log"
  size=$(docker image inspect "$name" --format '{{.Size}}' 2>/dev/null)
  id=$(docker image inspect "$name" --format '{{.Id}}' 2>/dev/null | cut -c8-19)
  printf '%s\tbuild_s=%s\trc=%s\tsize_GB=%s\tid=%s\t%s\n' "$name" "$t" "$rc" \
    "$(python3 -c "print(round(${size:-0}/1e9, 2))")" "$id" "$(date '+%F %T')" | tee -a "$OUT"
  { echo "== after $name $(date '+%F %T')"; df -h / | tail -1; docker system df; } >> bench/server/results/disk.txt
done
