#!/usr/bin/env bash
# The complete measurement of docs/BDD_TRACES.md (level A) and of the pipeline overhead (level C),
# sequentially in one container pinned to one core (restartable: every step skips finished runs):
#   docker run -d --name bddreplay-measure --cpuset-cpus 5 --memory 3g -v "$PWD":/work -w /work \
#     -v <main repository>:/data:ro vibefta-bddreplay bench/bddreplay/run_all.sh
# (/data: the fault trees, for the pipeline runs of steps 4-5)
set -euo pipefail
M=bench/bddreplay/measure.py
R=bench/results/bdd-replay
T=${TRACES:-build/bddtraces}
mkdir -p $R
LIBS="own cudd buddy sylvan oxidd adiar"
runs() { local s=""; for l in $LIBS; do for c in "$@"; do s="$s,$l:$c"; done; done; echo "${s#,}"; }

# 1. level A, the order VibeFTA chooses: defaults and equal memory, 5 rounds
python3 $M $T auto $R/auto.jsonl "$(runs defaults equal)" 5 all 60
# 2. robustness: the fixed dfs order, equal memory, 3 rounds
python3 $M $T dfs $R/dfs.jsonl "$(runs equal)" 3 all 60
# 3. tuning grid on the training trees (1 round), choice by tune.py, evaluation on the rest (5 rounds)
GRID="own:tuned:and_div=1;ite_div=4,own:tuned:and_div=1;ite_div=8,own:tuned:and_div=2;ite_div=4"
GRID="$GRID,own:tuned:and_div=2;ite_div=8,own:tuned:and_div=4;ite_div=8,own:tuned:and_div=2;ite_div=16"
for u in 256 4096; do for c in 262144 1048576 4194304; do GRID="$GRID,cudd:tuned:unique=$u;cache=$c"; done; done
for n in 1048576 8388608; do for r in 1 4 16; do GRID="$GRID,buddy:tuned:nodes=$n;ratio=$r"; done; done
for r in 0 1 2; do for i in 4 10; do GRID="$GRID,sylvan:tuned:ratio=$r;initial=$i"; done; done
for r in 2 4 16 64; do GRID="$GRID,oxidd:tuned:cache_ratio=$r"; done
python3 $M $T auto $R/tuning-grid.jsonl "$GRID" 1 bench/bddreplay/train.tsv 60
TUNED=$(python3 bench/bddreplay/tune.py $R/tuning-grid.jsonl)
python3 $M $T auto $R/tuned.jsonl "$TUNED" 5 bench/bddreplay/eval.tsv 60   # compared with step 1 on these trees
# 4. level C: whole pipeline (own vs own-iface vs external engines vs cudd-direct), 3 rounds
VIBEFTA=build/engines/vibefta python3 bench/bddreplay/overhead.py bench/bddreplay/pipeline_trees.tsv \
  $R/pipeline.jsonl own,own-iface,cudd,cudd-direct,sylvan,oxidd,buddy 3 60
# 5. the same with the clock around every library call (build engines-timing)
VIBEFTA=build/engines-timing/vibefta python3 bench/bddreplay/overhead.py bench/bddreplay/pipeline_trees.tsv \
  $R/pipeline-timing.jsonl own-iface,cudd,sylvan,oxidd,buddy 3 60
echo "all measurements done"
