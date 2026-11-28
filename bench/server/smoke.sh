#!/bin/bash
# One small tree per competitor image (correctness of the x86 images only, not timed):
#   bench/server/smoke.sh [TREE]        default aralia/baobab2 (Open-PSA XML + the Coyan artifact's Galileo file)
# Commands as in bench/bench.py (cold probability task, mission time 1). Prints one line per tool.
cd "$(dirname "$0")/../.."
T=${1:-baobab2}
XML=tests/models/aralia/$T.xml
DFT=benchmarks/external/coyan-artifact/extracted/benchmarks/dfts/aralia/$T.dft
TMP=bench/server/tmp-smoke; mkdir -p $TMP
run() { docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp --cpuset-cpus "${CPU:-5}" --memory 3g --memory-swap 3g -v "$PWD":/work -w /work "$@"; }
p() { printf '%-14s %s\n' "$1" "$2"; }
p vibefta "$(run fta-dev-next bench/p2/bin/main analyze $XML --mission 1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["results"][0]["probability"]["value"])')"
p phase1-snap "$(run fta-dev-next bench/bin/fta-d1f98f6-x86 analyze $XML --mission 1 | python3 -c 'import json,sys; print(json.load(sys.stdin)["results"][0]["probability"]["value"])')"
p scram "$(run fta-bench-scram sh -c "scram -l 0 --probability 1 --mission-time 1 --bdd /work/$XML -o /tmp/o.xml && grep -o 'probability=\"[^\"]*\"' /tmp/o.xml | head -1")"
p scram-cpp "$(run fta-bench-scram-cpp sh -c "scram-cli -l 0 --bdd --mission-time 1 /work/$XML -o /tmp/o.xml && grep -o 'probability=\"[^\"]*\"' /tmp/o.xml | head -1")"
p praxis-best "$(run fta-bench-praxis praxis-cli --algorithm bdd --mission-time 1 --variable-order dfs-scram /work/$XML | grep -o '<top-event-probability>[^<]*')"
p storm-t "$(run fta-bench-storm-timed storm-timed -dft /work/$DFT --timebound 1 --bdd --sylvan:threads 1 | grep -o 'System failure probability.*')"
p coyan "$(run fta-bench-coyan /opt/coyan/target/release/coyan-cli solve --input /work/$DFT --solver-path /opt/gpmc/bin/gpmc --timepoint 1 --timeout-s 65 | grep -o '"TEP":[^,}]*')"
p coyan-d4 "$(run fta-bench-coyan-d4 /opt/coyan/target/release/coyan-cli solve --input /work/$DFT --solver-path /opt/d4/d4-gpmc-iface --timepoint 1 --timeout-s 65 | grep -o '"TEP":[^,}]*')"
run fta-dev-next python3 -I bench/xfta/make_script.py gen $XML $TMP/xfta --task prob --mission 1 > /dev/null
p xfta-2.0.2 "$(run fta-bench-xfta sh -c "cd /work/$TMP/xfta && /opt/xfta/2.0.2/xftar run.xfta > /dev/null && tail -1 result.tsv")"
p xfta-2.0.1 "$(run fta-bench-xfta sh -c "cd /work/$TMP/xfta && /opt/xfta/2.0.1/xftar run.xfta > /dev/null && tail -1 result.tsv")"
rm -rf $TMP
