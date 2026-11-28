#!/bin/sh
# WASM engine == native engine on the editor's example models (Node from the dev image).
set -e
cd "$(dirname "$0")/../.."
out=build/wasm-check && rm -rf "$out" && mkdir -p "$out"
docker run --rm -v "$PWD":/work -w /work fta-dev sh -c "for m in web/public/examples/*.json; do
  ./build/release/vibefta analyze \$m --task probability,importance,mcs,gates,curve --top-k 20 --curve 0:1:11 -o $out/\$(basename \$m); done"
docker run --rm -v "$PWD":/work -w /work fta-dev node tests/wasm/check_wasm.mjs "$out" web/public/examples/*.json
