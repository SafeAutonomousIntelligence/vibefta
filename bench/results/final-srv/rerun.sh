#!/bin/bash
# Rerun of the tree-repetitions discarded under plan section 5 (foreign load), same runner and settings;
# job lists = the original jobs.json filtered to the disturbed (tree, rep) units. Originals untouched.
cd ~/fta
for part in a c b; do
  extra=(); [ $part = b ] && extra=(--act-lists bench/samples/final-b-acts.json)
  echo "$(date "+%F %T") rerun $part"
  taskset -c 0,8,16,24 python3 bench/server/fq.py run "$part" bench/results/final-srv/rerun-$part "${extra[@]}"
  echo "$(date "+%F %T") rerun $part rc=$?"
done
echo "$(date "+%F %T") rerun done"
