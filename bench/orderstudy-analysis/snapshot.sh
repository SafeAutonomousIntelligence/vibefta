#!/bin/bash
# Copies the current order-study dataset (read only) into bench/orderstudy-analysis/snapshot/ (not committed).
# usage: bench/orderstudy-analysis/snapshot.sh [SOURCE_RESULTS_DIR]
# Default source: the data agent's worktree. Only reads the source; writes only below this directory.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=${1:?usage: snapshot.sh <orderstudy results dir>}
DST="$HERE/snapshot"
mkdir -p "$DST"
for f in features.jsonl.gz modules.jsonl.gz modules.txt.gz trees.jsonl.gz sizes.jsonl.gz table.tsv.gz report.md exact_cost.jsonl.gz; do
  if [ -f "$SRC/$f" ]; then cp -p "$SRC/$f" "$DST/"; fi
done
# shard files of evaluation runs in progress (merged by key in common.py)
rm -f "$DST"/sizes.*.jsonl
for f in "$SRC"/sizes.*.jsonl; do
  if [ -f "$f" ]; then cp -p "$f" "$DST/"; fi
done
date "+%Y-%m-%d %H:%M:%S" > "$DST/SNAPSHOT_TIME"
ls -la "$DST"
