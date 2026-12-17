#!/bin/bash
# Timing run of Coyan default (GPMC) and Coyan -n / --negate-or (GPMC) without SharpSAT-TD (2026-12-15).
# Why: in the first variant run (coyanvar.sh, bench/results/coyanvar-srv/main) the GPMC runs had the same CPU time as in
# the rerun (geomean 0.98) but 1.34x its compute time: off-CPU waits of tens of ms (p95 ~1 s) while the SharpSAT-TD
# jobs ran (00-09 h), none after they ended. Solved counts of that run stand; its times are not used.
# This run: the same queue rules, corpora, slots, limits and --adaptive as coyanvar.sh, configs
# bench/server/configs/coyann.json, seed 20261215. Default Coyan is the anchor: its times must match the rerun's.
# Run in ~/fta-coyanvar:
#   setsid nohup bash bench/server/coyann.sh > bench/results/coyanvar-srv/coyann.log 2>&1 < /dev/null &
# Resume after an interruption: the same command. Progress: python3 bench/server/fq.py status bench/results/coyanvar-srv/main2
cd "$(dirname "$0")/../.."
OUT=${OUT:-bench/results/coyanvar-srv}
mkdir -p "$OUT"
echo "$(date '+%F %T') coyann.sh start (pid $$)"
export FQ_NOTE="Timing run: Coyan default and -n (--negate-or), GPMC, without SharpSAT-TD. The first variant run \
(bench/results/coyanvar-srv/main) had off-CPU waits in the GPMC runs while SharpSAT-TD jobs ran; its solved counts stand, \
its times are replaced by this run. Slots as in the rerun (CPUs 1-4, 9-12); default Coyan is the anchor to the rerun."
taskset -c 0,8,16,24 python3 bench/server/fq.py run main "$OUT/main2" \
  --corpora core,wang200,ncsu,openpra,robotics,rerun-ccfx,rerun-fresh --configs bench/server/configs/coyann.json \
  --reps 3 --timeout 60 --mem 6g --cpus "1 2 3 4 9 10 11 12" --seed 20261215 --adaptive --name-prefix coyann-
rc=$?
echo "$(date '+%F %T') coyann.sh rc=$rc"
exit $rc
