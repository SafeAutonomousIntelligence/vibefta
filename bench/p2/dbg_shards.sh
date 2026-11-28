#!/bin/bash
# Phase 2F: bench/p2/dbg.sh over shard files PREFIX0.txt ... (one container per core of CORES):
#   bench/p2/dbg_shards.sh BIN POLICY PREFIX OUTPREFIX
HERE=$(cd "$(dirname "$0")/../.." && pwd)
BIN=$1; POL=$2; PREFIX=$3; OUT=$4
CORES=(${CORES:-1 2 3 4 5 6})
for i in "${!CORES[@]}"; do
  [ -s "$PREFIX$i.txt" ] || continue
  CORE=${CORES[$i]} bash "$HERE/bench/p2/dbg.sh" "$BIN" "$POL" "$OUT$i.txt" $(cat "$PREFIX$i.txt") &
done
wait
echo "finished $OUT"
