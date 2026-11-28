#!/bin/bash
# Copy this checkout to the server (`ssh $HOST`) as ~/fta.
#   bench/server/sync.sh            code of this checkout + data of the main checkout (MAIN)
# Code: this checkout without .git, .claude/, build/, bench/results/ (results stay where they are made).
# Data (gitignored, so taken from MAIN): benchmarks/external (about 1.8 GB, the same tree versions as on
# the Mac) and bench/converted (Galileo/robotics conversions used by the samples).
# No --delete: files made on the server (bench/results, bench/bin, bench/p2/bin) are kept.
set -e
HERE=$(cd "$(dirname "$0")/../.." && pwd)
MAIN=${MAIN:-$PWD}
HOST=${HOST:?set HOST to the ssh name of the server}
rsync -a --exclude .git --exclude .claude/ --exclude /build/ --exclude 'build-*/' --exclude /bench/results/ \
  --exclude .ccache/ --exclude node_modules/ --exclude /bench/bin/ --exclude /bench/p2/bin/ \
  "$HERE"/ "$HOST":fta/
rsync -a "$MAIN"/benchmarks/external/ "$HOST":fta/benchmarks/external/
rsync -a "$MAIN"/bench/converted/ "$HOST":fta/bench/converted/
ssh "$HOST" 'du -sh fta fta/benchmarks/external fta/bench/converted'
