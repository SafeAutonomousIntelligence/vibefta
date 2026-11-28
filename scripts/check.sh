#!/usr/bin/env bash
# Local CI: everything must pass before a commit (DESIGN §13 working rules).
# Run inside the dev container:  docker run --rm -v "$PWD":/work -w /work fta-dev scripts/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n==> %s\n' "$*"; }

step "configure + build (dev)"
cmake --preset dev >/dev/null
cmake --build --preset dev

step "unit tests (dev)"
./build/dev/vibefta_tests

step "unit tests on a small (256 KB) stack"
( ulimit -s 256 && ./build/dev/vibefta_tests >/dev/null ) && echo "ok"

step "configure + build (asan/ubsan)"
cmake --preset asan >/dev/null
cmake --build --preset asan
./build/asan/vibefta_tests

step "corpus load test"
python3 tests/oracle/load_corpora.py --fta ./build/asan/vibefta

step "python oracle self-test + differential tests (engine vs oracle) + Aralia golden values"
cmake --preset release >/dev/null && cmake --build --preset release
( cd tests/oracle && FTA_DIFF_SEEDS="${FTA_DIFF_SEEDS:-40}" FTA_BIN=../../build/asan/vibefta python3 -m pytest -q -x \
    test_oracle.py test_generated.py test_differential.py )
( cd tests/oracle && FTA_BIN=../../build/release/vibefta python3 -m pytest -q -x test_aralia.py )

if [ "${FTA_CHECK_TIDY:-1}" = "1" ]; then
  step "clang-tidy (no recursion in core)"
  clang-tidy -p build/dev --quiet --checks='-*,misc-no-recursion' --warnings-as-errors='*' \
    core/src/pdag*.cpp core/src/bdd*.cpp 2>/dev/null || { echo "clang-tidy failed"; exit 1; }
fi

step "all checks passed"
