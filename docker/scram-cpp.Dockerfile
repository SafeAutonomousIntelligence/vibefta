# OpenPRA SCRAM fork ("SCRAM-CPP", Aras, Earthperson, Diaconeasa) built from source for benchmarking.
# Pinned commit of https://github.com/openpra-org/openpra-monorepo (apps/solvers/scram). Upstream build
# defaults are kept (Release, OpenMP, -march=native: the image is built on the machine that runs it).
#
# Build recipe = upstream's own benchmarking image at this commit (deploy/utilities/benchmarking/Dockerfile):
# Ubuntu 24.04, default GCC 13 (build-essential), cmake -G Ninja -DCMAKE_BUILD_TYPE=Release,
# `cmake --build . --target scram-cli`. Building *all* targets fails only in scram-node (the Node.js addon,
# needs napi.h from node-addon-api/cmake-js), which is not needed for the CLI. No source patches.
# Boost 1.88, libxml2 2.14.3 and p-ranav/indicators v2.3 are fetched by upstream CMake (FetchContent) at configure
# time, so no -dev packages are needed. Flags as built: -O3 -DNDEBUG -march=native -fopenmp -std=gnu++23 (GCC 13.3).
# Note: no source file at this commit uses OpenMP (no pragmas, libgomp not linked) -> the solver is single-threaded.
# Build: docker build --cpuset-cpus 4-9 -f docker/scram-cpp.Dockerfile -t fta-bench-scram-cpp docker
FROM ubuntu:24.04
ARG COMMIT=b7eaeb3651311d4acd62c576b6d7ddd6e78420f6
ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates build-essential cmake ninja-build \
 && rm -rf /var/lib/apt/lists/*
RUN git init -q /opt/openpra && cd /opt/openpra && git remote add origin https://github.com/openpra-org/openpra-monorepo \
 && git sparse-checkout set apps/solvers/scram && git fetch -q --depth 1 origin $COMMIT && git checkout -q FETCH_HEAD \
 && git rev-parse HEAD > /opt/scram-cpp.commit && test "$(cat /opt/scram-cpp.commit)" = "$COMMIT"
RUN cd /opt/openpra/apps/solvers/scram && mkdir -p build && cd build \
 && cmake -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTS=OFF .. \
 && cmake --build . --target scram-cli \
 && test -x targets/scram/scram-cli \
 && ln -s /opt/openpra/apps/solvers/scram/build/targets/scram/scram-cli /usr/local/bin/scram-cli \
 && scram-cli --version
# python3: the benchmark harness runs its job runner (bench/runner.py) inside the tool's container
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /work
