#!/bin/bash
# Placement variants of the calibration (bench/server/calib.sh), and the core clocks under load:
#   bench/server/calib_extra.sh OUT TREE REPS
# n2x: one container per CCD (cores 2, 10); n4c0: 4 containers on CCD0 only (1-4); n8c0: 8 on CCD0 (0-7);
# n8c1: 8 on CCD1 (8-15). During each level, the clock of every logical CPU is sampled once from /proc/cpuinfo
# (3 s after the start) and written to OUT.mhz ("<label> <min> <median> <max> MHz over the loaded CPUs").
cd "$(dirname "$0")/../.."
OUT=$1; TREE=$2; REPS=$3
START=$(date '+%FT%T')
quiet() {
  for i in $(seq 1 180); do
    l=$(bash bench/server/loadlog.sh idle)
    f=$(bash bench/server/loadlog.sh snapshot | sed -n 's/^foreign busy processes: //p')
    if [ -z "$(who)" ] && [ -z "$f" ] && python3 -c "import sys; sys.exit(0 if float('${l/,/.}') >= 95 else 1)"; then return 0; fi
    echo "waiting: idle $l %, foreign '$f'" >> "$OUT.wait"; sleep 10
  done
  exit 1
}
mhz() {  # label cpus...
  sleep 3
  awk -v want=" ${*:2} " '/^processor/ {p=$3} /^cpu MHz/ {if (index(want, " " p " ")) print $4}' /proc/cpuinfo | sort -n |
    awk -v l="$1" '{a[NR]=$1} END {printf "%s %.0f %.0f %.0f MHz\n", l, a[1], a[int((NR+1)/2)], a[NR]}' >> "$OUT.mhz"
}
run() { quiet; mhz "$@" & LABEL=$1 bash bench/server/calib.sh "$OUT" "$TREE" "$REPS" "${@:2}"; wait; }
run n1 2
run n2x 2 10
run n4c0 1 2 3 4
run n4 2 3 10 11
run n8c0 0 1 2 3 4 5 6 7
run n8c1 8 9 10 11 12 13 14 15
run n8 1 2 3 4 9 10 11 12
run n16 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15
mkdir -p bench/server/results/manifests
python3 bench/server/manifest.py "bench/server/results/manifests/calib-$(basename "$OUT" .txt).manifest.json" \
  --name "calib-$(basename "$OUT" .txt)" --kind calib --cpus "$(seq -s ' ' 0 15)" --mem "${MEM:-3g}" \
  --memswap "${MEM:-3g}" --image "${IMAGE:-fta-dev-next}" --bin "${BIN:-bench/p2/bin/main}" --tree "$TREE" \
  --reps "$REPS" --start "$START" --loadbefore "$OUT.load" \
  --order "levels one after another, each after a quiet check; REPS cold processes back to back per container" \
  --levels "n1: 2; n2x: 2,10; n4c0: 1-4; n4: 2,3,10,11; n8c0: 0-7; n8c1: 8-15; n8: 1-4,9-12; n16: 0-15" \
  --note "placement variants; clocks under load in $OUT.mhz; no time limit; results $OUT"
