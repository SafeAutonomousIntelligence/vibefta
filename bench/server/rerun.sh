#!/bin/bash
# The rerun on the server (research/rerun_plan.md): two parts, one after another, each a work-queue run of
# bench/server/fq.py.
#   main   all tools and VibeFTA configurations in ONE queue (bench/server/configs/rerun-main.json; a unit = all
#          configurations of one tree in one repetition, back to back in one slot, first configuration rotating),
#          trees: the 1122 trees of the final run + their 94 CCF-expanded versions + the fresh trees
#          (bench/samples/rerun-ccfx.tsv, rerun-fresh.tsv); 8 slots (CPUs 1-4, 9-12), 60 s, 6 GB
#          (memory = memory+swap), 3 repetitions; ablation switches only where they act
#          (bench/samples/rerun-acts.json; fresh trees: every switch).
#   check  the 98 trees only VibeFTA solved in the final run (+ the CCF-expanded versions of the CCF ones),
#          bench/samples/rerun-check98.txt, configurations bench/server/configs/rerun-check.json; 4 slots
#          (CPUs 2, 3, 10, 11), 1200 s, 32 GB, 1 repetition.
# Start detached from ~/fta:
#   nohup setsid bash bench/server/rerun.sh > bench/results/rerun-srv/rerun.log 2>&1 < /dev/null &
# Resume after an interruption: the same command (finished parts pass quickly, jobs with a record too).
# The scheduler and the load log run on CPUs 0 and 8 (+ SMT siblings 16, 24), away from the job CPUs.
cd "$(dirname "$0")/../.."
OUT=${OUT:-bench/results/rerun-srv}
SETS=core,wang200,ncsu,openpra,robotics,rerun-ccfx,rerun-fresh
SEED=20261204
mkdir -p "$OUT"
echo "$(date '+%F %T') rerun.sh start (pid $$)"
for part in main check; do
  if [ $part = main ]; then
    args=(--configs bench/server/configs/rerun-main.json --act-lists bench/samples/rerun-acts.json)
  else
    args=(--configs bench/server/configs/rerun-check.json --trees-file bench/samples/rerun-check98.txt --reps 1
          --timeout 1200 --mem 32g --cpus "2 3 10 11" --warmup-ref 3.01)
  fi
  echo "$(date '+%F %T') part $part ${args[*]}"
  taskset -c 0,8,16,24 python3 bench/server/fq.py run "$part" "$OUT/$part" --corpora $SETS --seed $SEED \
    --name-prefix rerun- "${args[@]}"
  rc=$?
  echo "$(date '+%F %T') part $part rc=$rc"
  if [ $rc -ne 0 ]; then echo "stopped: part $part did not finish (rc $rc); resume with the same command"; exit $rc; fi
done
echo "$(date '+%F %T') rerun.sh done"
