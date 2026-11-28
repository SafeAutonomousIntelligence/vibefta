# Fault-tree BDD trace replay (level-A library comparison, docs/BDD_TRACES.md): the vibefta-engines
# image (CUDD 3.0.0, Sylvan 1.9.4 + Lace 1.5.3, BuDDy 2.4 @5aca063, OxiDD 0.13.0, clang-18, Rust
# 1.91.0) plus Adiar 2.1.1 and the dependencies of the native-Rust OxiDD replay driver.
#
# Build (context = bench/bddreplay):
#   docker build --cpuset-cpus 4-9 --memory 3g -f docker/bddreplay.Dockerfile -t vibefta-bddreplay bench/bddreplay
# Use:
#   docker run --rm --cpuset-cpus 4-9 --memory 3g -v "$PWD":/work -w /work vibefta-bddreplay bench/bddreplay/build.sh
#
# Pinned: Adiar 2.1.1 (MIT) github.com/SSoelvsten/adiar tag v2.1.1 = c27e1c2216d614c88287e9677d69c1d4c4ae9de0
#         (with its TPIE submodule, LGPL-3.0; Boost from Ubuntu 24.04)
FROM vibefta-engines

RUN apt-get update && apt-get install -y --no-install-recommends libboost-dev libboost-filesystem-dev \
      libboost-system-dev libboost-date-time-dev libboost-chrono-dev libboost-thread-dev \
    && rm -rf /var/lib/apt/lists/*

# ---- Adiar sources (external-memory BDDs). The replay build compiles it as a CMake subproject
# (bench/bddreplay/CMakeLists.txt, as bdd-benchmark does) with the same clang-18 -O3.
ARG ADIAR_COMMIT=c27e1c2216d614c88287e9677d69c1d4c4ae9de0
RUN git clone -q https://github.com/SSoelvsten/adiar.git /opt/adiar-src \
 && cd /opt/adiar-src && git checkout -q --detach ${ADIAR_COMMIT} \
 && git submodule update -q --init --recursive \
 && test "$(git rev-parse HEAD)" = "${ADIAR_COMMIT}" && echo "${ADIAR_COMMIT}" > /opt/adiar-src/COMMIT

# ---- OxiDD replay driver: fetch the pinned crates into the image (offline builds later)
COPY oxidd-replay/Cargo.toml oxidd-replay/Cargo.lock /opt/oxidd-replay/
RUN mkdir -p /opt/oxidd-replay/src && echo 'fn main() {}' > /opt/oxidd-replay/src/main.rs \
 && cd /opt/oxidd-replay && cargo fetch --locked -q && cargo build --release --locked -q && rm -rf target

ENV ADIAR_SRC=/opt/adiar-src CARGO_OFFLINE=--offline
WORKDIR /work
