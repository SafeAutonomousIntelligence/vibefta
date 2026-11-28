#!/bin/sh
# Writes the PDAG modules of each selected tree (FTA_DUMP_MODULES) for the order-headroom study.
cd /work
while IFS="$(printf '\t')" read -r id path; do
  out=bench/headroom/dumps/$(echo "$id" | tr / _).txt
  rm -f "$out"
  FTA_DUMP_MODULES=$out timeout 300 ./build/release/vibefta analyze "$path" --mission 1 > /dev/null 2>&1
  echo "$id $(grep -c '^module' "$out" 2>/dev/null) modules"
done
