#!/bin/bash
# Coyan variants asked for by Coyan's author (2026-12-14): Coyan default (GPMC), Coyan -n / --negate-or (GPMC),
# Coyan with SharpSAT-TD (docker/coyan-sstd.Dockerfile), one work queue of bench/server/fq.py
# (configs bench/server/configs/coyanvar.json), on the trees Coyan reads in the rerun (rerun.sh: the same corpora;
# trees without a Galileo file get no job): 1288 trees, 60 s, 6 GB (memory = memory+swap), 3 repetitions,
# interleaved per tree, seed 20261214.
# Slots as in the rerun (rerun.sh): 8 slots on CPUs 1-4, 9-12; scheduler and load log on CPUs 0, 8 (+ SMT 16, 24).
# Started on a quiet machine, after the splitting check (bench/server/coyanvar_after_split.sh); the first attempt on
# 3 slots next to the splitting check (2026-12-14 09:51-10:23, 51 units) was stopped and kept as discarded in
# bench/results/coyanvar-srv/main-3slots-discarded, so that the times are comparable with the paper's run.
# --adaptive: no repetition 3 for a configuration and tree that failed in repetitions 1 and 2 (it cannot change
# "solved in >= 2 of 3", and such a tree has no time).
# Run in ~/fta-coyanvar (a copy of the needed files; ~/fta is not touched):
#   setsid nohup bash bench/server/coyanvar.sh > bench/results/coyanvar-srv/coyanvar.log 2>&1 < /dev/null &
# Resume after an interruption: the same command. Progress: python3 bench/server/fq.py status bench/results/coyanvar-srv/main
cd "$(dirname "$0")/../.."
OUT=${OUT:-bench/results/coyanvar-srv}
mkdir -p "$OUT"
echo "$(date '+%F %T') coyanvar.sh start (pid $$)"
export FQ_NOTE="Coyan variants for Coyan's author: default, -n (--negate-or), SharpSAT-TD. Started after the splitting check \
ended (quiet machine); slots as in the rerun (CPUs 1-4, 9-12). A first attempt on 3 slots next to the splitting check was \
stopped after 51 units: bench/results/coyanvar-srv/main-3slots-discarded (not used). Validation before the run: \
bench/results/coyanvar-srv/validate (12 trees, 1 repetition; not part of the results)."
taskset -c 0,8,16,24 python3 bench/server/fq.py run main "$OUT/main" \
  --corpora core,wang200,ncsu,openpra,robotics,rerun-ccfx,rerun-fresh --configs bench/server/configs/coyanvar.json \
  --reps 3 --timeout 60 --mem 6g --cpus "1 2 3 4 9 10 11 12" --seed 20261214 --adaptive --name-prefix coyanvar-
rc=$?
echo "$(date '+%F %T') coyanvar.sh rc=$rc"
exit $rc
