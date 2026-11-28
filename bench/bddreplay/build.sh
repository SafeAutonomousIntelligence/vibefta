#!/usr/bin/env bash
# Builds VibeFTA (engines preset, with the recorder) and the replay drivers, inside the
# vibefta-bddreplay image (docs/BDD_TRACES.md):
#   docker run --rm --cpuset-cpus 4-9 --memory 3g -v "$PWD":/work -w /work vibefta-bddreplay bench/bddreplay/build.sh
set -euo pipefail
cmake --preset engines >/dev/null
cmake --build --preset engines >/dev/null
cmake -S bench/bddreplay -B build/bddreplay -G Ninja >/dev/null
cmake --build build/bddreplay
if command -v cargo >/dev/null; then
  # OxiDD driver (native Rust); dependencies pinned by Cargo.lock, fetched into the image's cache
  (cd bench/bddreplay/oxidd-replay && CARGO_TARGET_DIR=/work/build/bddreplay/cargo cargo build --release --locked -q ${CARGO_OFFLINE:-})
  cp build/bddreplay/cargo/release/oxidd-replay build/bddreplay/replay-oxidd
fi
ls build/bddreplay | grep '^replay-'
