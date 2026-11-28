#!/bin/bash
# All calibration runs (bench/server/calib.sh) for one tree:
#   bench/server/calib_all.sh OUT TREE REPS
# Before each level the machine must be quiet: nobody logged in, no foreign process above 20 % CPU,
# all 32 CPUs >= 95 % idle over 1 s; otherwise wait (up to 30 min per level, then stop).
cd "$(dirname "$0")/../.."
OUT=$1; TREE=$2; REPS=$3
START=$(date '+%FT%T')
quiet() {
  for i in $(seq 1 180); do
    l=$(bash bench/server/loadlog.sh idle)
    f=$(bash bench/server/loadlog.sh snapshot | sed -n 's/^foreign busy processes: //p')
    if [ -z "$(who)" ] && [ -z "$f" ] && python3 -c "import sys; sys.exit(0 if float('${l/,/.}') >= 95 else 1)"; then return 0; fi
    echo "waiting: idle $l %, users '$(who | awk '{print $1}' | tr '\n' ' ')', foreign '$f'" >> "$OUT.wait"
    sleep 10
  done
  echo "machine not quiet for 30 min, stopped" >> "$OUT.wait"; exit 1
}
run() { quiet; LABEL=$1 bash bench/server/calib.sh "$OUT" "$TREE" "$REPS" "${@:2}"; }
for c in 0 1 4 7 8 9 12 15; do run seq $c; done   # alone, one CPU after another
run n1 2
run smt2 2 18                                     # two SMT siblings of physical core 2
run n4 2 3 10 11
run n8 1 2 3 4 9 10 11 12
run n12 1 2 3 4 5 6 9 10 11 12 13 14
run n16 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15
run n1b 2                                         # alone again at the end (drift check)
mkdir -p bench/server/results/manifests
python3 bench/server/manifest.py "bench/server/results/manifests/calib-$(basename "$OUT" .txt).manifest.json" \
  --name "calib-$(basename "$OUT" .txt)" --kind calib --cpus "$(seq -s ' ' 0 15) 18" --mem "${MEM:-3g}" \
  --memswap "${MEM:-3g}" --image "${IMAGE:-fta-dev-next}" --bin "${BIN:-bench/p2/bin/main}" --tree "$TREE" \
  --reps "$REPS" --start "$START" --loadbefore "$OUT.load" \
  --order "levels one after another, each after a quiet check (no user, no foreign process > 20 % CPU, >= 95 % idle); in each container REPS cold processes back to back; rep 1 reported separately (cold)" \
  --levels "seq: CPUs 0,1,4,7,8,9,12,15 one at a time; n1: 2; smt2: 2,18 (SMT siblings of core 2); n4: 2,3,10,11; n8: 1-4,9-12; n12: 1-6,9-14; n16: 0-15; n1b: 2" \
  --note "no time limit (runs of 1-10 s); results $OUT"
