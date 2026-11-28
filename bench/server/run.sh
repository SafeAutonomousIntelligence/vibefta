#!/bin/bash
# Server version of bench/p2/run.sh (interleaved A/B, bench/p2/ab.py), run on the server in ~/fta:
#   bench/server/run.sh CONFIGS.json SAMPLE.tsv
# Env: CORES (logical CPUs, one container each; default "1 2 3 4 9 10 11 12": physical cores, both CCDs,
#      no SMT siblings), MEM (default 3g), TIMEOUT (default 60), IMAGE (default fta-dev-next).
# Differences to bench/p2/run.sh: --memory-swap = --memory (cgroup v1 here: without it a container may use
# up to the same amount again in host swap, and the 3 GB limit is not a hard limit; found 2026-11-25),
# containers run as our uid (no root-owned files on the shared machine),
# everything (data, bench/bin) comes from this checkout, and the machine load is recorded
# (bench/server/loadlog.sh: a snapshot before, one line per 30 s during the run) next to the results.
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
CFG=$1
SAMPLE=$2
CORES=(${CORES:-1 2 3 4 9 10 11 12})
N=${#CORES[@]}
R=$HERE/bench/results/p2-runs
mkdir -p "$R"
TAG=$(basename "$CFG" .json)
START=$(date '+%FT%T')
bash "$HERE/bench/server/loadlog.sh" snapshot > "$R/$TAG.load-before.txt"
bash "$HERE/bench/server/loadlog.sh" watch "$R/$TAG.load.tsv" 30 &
LOGPID=$!
pids=()
for i in $(seq 0 $((N - 1))); do
  docker run --rm --user "$(id -u):$(id -g)" --cpuset-cpus "${CORES[$i]}" --memory "${MEM:-3g}" --memory-swap "${MEM:-3g}" \
    -v "$HERE":/work -v "$HERE/bench/bin":/bin0:ro -w /work ${IMAGE:-fta-dev-next} \
    python3 bench/p2/ab.py "$CFG" "$SAMPLE" "$i/$N" "${TIMEOUT:-60}" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait $p; done
kill $LOGPID
for name in $(python3 -c "import json,sys; print(' '.join(c['name'] for c in json.load(open(sys.argv[1]))))" "$HERE/$CFG"); do
  cat "$R"/$name.[0-9]*.jsonl > "$R/$name.jsonl" && rm -f "$R"/$name.[0-9]*.jsonl
done
# run manifest (machine, CPUs, limits, image, binaries + commits, trees, times, load): next to the results and,
# small, under bench/server/results/manifests/ (committed)
mkdir -p "$HERE/bench/server/results/manifests"
python3 "$HERE/bench/server/manifest.py" "$R/$TAG.manifest.json" --name "$TAG" --kind ab --cpus "${CORES[*]}" \
  --mem "${MEM:-3g}" --memswap "${MEM:-3g}" --timeout "${TIMEOUT:-60}" --image "${IMAGE:-fta-dev-next}" \
  --configs "$CFG" --sample "$SAMPLE" --reps 1 --start "$START" \
  --order "bench/p2/ab.py: shards balanced by expected time (longest first); configurations interleaved tree by tree, first configuration rotating" \
  --loadbefore "$R/$TAG.load-before.txt" --loadlog "$R/$TAG.load.tsv" --note "${NOTE:-}"
cp "$R/$TAG.manifest.json" "$HERE/bench/server/results/manifests/"
echo "finished $CFG $(date '+%F %T')"
