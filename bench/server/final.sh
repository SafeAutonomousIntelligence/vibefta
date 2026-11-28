#!/bin/bash
# The final benchmark on the server (research/final_run_plan.md, research/final_run_launch.md): parts (a), (c), (b)
# one after another, each a work-queue run of bench/server/fq.py at 8 jobs, 60 s, 6 GB (memory = memory+swap),
# 3 repetitions. Part (b) runs each switch only on the trees where it acts, plus a one-pass verification
# sample, from the committed lists bench/samples/final-b-acts.json (fq.py act-lists). Start detached from ~/fta:
#   nohup setsid bash bench/server/final.sh > bench/results/final-srv/final.log 2>&1 < /dev/null &
# Resume after an interruption: the same command (finished parts are passed quickly, jobs with a record too).
# The scheduler and the load log run on CPUs 0 and 8 (+ SMT siblings 16, 24), away from the 8 job CPUs.
cd "$(dirname "$0")/../.."
OUT=${OUT:-bench/results/final-srv}
mkdir -p "$OUT"
echo "$(date '+%F %T') final.sh start (pid $$)"
for part in a c b; do
  extra=()
  [ $part = b ] && extra=(--act-lists bench/samples/final-b-acts.json)
  echo "$(date '+%F %T') part $part ${extra[*]}"
  taskset -c 0,8,16,24 python3 bench/server/fq.py run "$part" "$OUT/$part" "${extra[@]}"
  rc=$?
  echo "$(date '+%F %T') part $part rc=$rc"
  if [ $rc -ne 0 ]; then echo "stopped: part $part did not finish (rc $rc); resume with the same command"; exit $rc; fi
done
echo "$(date '+%F %T') final.sh done"
