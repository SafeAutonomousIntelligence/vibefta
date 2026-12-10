#!/bin/sh
# Builds the engine as WebAssembly for the web editor: web/src/engine/wasm/vibefta.{mjs,wasm}.
# Runs in the pinned Emscripten image (amd64; emulated on Apple silicon).
set -e
cd "$(dirname "$0")/.."
docker run --rm --platform linux/amd64 -v "$PWD":/src -w /src emscripten/emsdk:3.1.74 sh -c '
  emcmake cmake -S . -B build/wasm -DCMAKE_BUILD_TYPE=Release -DFTA_TESTS=OFF >/dev/null &&
  cmake --build build/wasm -j4'
mkdir -p web/src/engine/wasm
cp build/wasm/vibefta.mjs build/wasm/vibefta.wasm web/src/engine/wasm/
ls -la web/src/engine/wasm
