#!/usr/bin/env bash
# Engine verification (docs/ENGINES.md), inside the vibefta-engines image:
#   docker run --rm --cpuset-cpus 4-9 --memory 3g -v "$PWD":/work -w /work vibefta-engines bench/engines/verify.sh
set -uo pipefail
ENGINES="${ENGINES:-own-iface,cudd,sylvan,oxidd,buddy}"
cmake --preset engines >/dev/null && cmake --build --preset engines >/dev/null || exit 1
echo "==> unit tests"
./build/engines/vibefta_tests | tail -3
echo "==> Aralia cross-engine check (probability, importance, cut sets, gates)"
python3 bench/engines/verify_engines.py build/engines/vibefta tests/models/aralia "$ENGINES" | grep -v " done$"
for e in ${ENGINES//,/ }; do
  echo "==> oracle differential + Aralia golden values: $e"
  ( cd tests/oracle && FTA_BIN=../../build/engines/vibefta FTA_EXTRA_ARGS="--bdd-engine $e" \
      FTA_DIFF_SEEDS="${FTA_DIFF_SEEDS:-150}" python3 -m pytest -q test_differential.py test_aralia.py 2>&1 | tail -2 )
done
