#!/bin/sh
# Order-headroom experiment (CUDD 3.0.0). From the project root:
#   docker build --cpuset-cpus 4-9 -f docker/cudd.Dockerfile -t fta-headroom docker
#   docker run --rm --cpuset-cpus 4-9 --memory 6g -v "$PWD":/work -w /work/bench/headroom \
#       -e RESTARTS=5 -e START_FREE_GB=1.2 fta-headroom sh run.sh JOBS [headroom caps, e.g. --max-live 8000000]
# headroom.cpp is compiled here at run time (into bin/), then driver.py runs the selected modules,
# split into restartable steps, as JOBS parallel single-threaded processes (see driver.py)
# and writes results.tsv, orders.tsv and out/ (per-module rows, orders and progress logs).
set -e
cd "$(dirname "$0")"
mkdir -p bin
g++ -O2 -std=c++17 headroom.cpp -I/opt/cudd/include -L/opt/cudd/lib -lcudd -lm -o bin/headroom
exec python3 driver.py "$@"
