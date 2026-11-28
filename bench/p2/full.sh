#!/bin/bash
# Phase 2 final run: snapshot, main with Phase 2B, and this branch, interleaved, on every corpus
# (development: core, wang200, robotics; test: ncsu, openpra). Lists: bench/p2/mk_full.py.
cd "$(dirname "$0")/../.."
for c in ${CORPORA:-core wang200 robotics ncsu openpra}; do
  sed "s/\"name\": \"fd-/\"name\": \"full-$c-/" bench/p2/configs/final.json > bench/results/p2-runs/final-$c.json
  bench/p2/run.sh bench/results/p2-runs/final-$c.json bench/results/p2-runs/full-$c.tsv
done
