# CUDD image for the BDD variable-order headroom study (bench/headroom).
# CUDD 3.0.0 (F. Somenzi, BSD-3), mirror https://github.com/ivmai/cudd,
# tag cudd-3.0.0 = commit f54f533303640afd5dbe47a05ebeabb3066f2a25.
# Build:  docker build --cpuset-cpus 4-9 -f docker/cudd.Dockerfile -t fta-headroom docker
# Use:    see bench/headroom/run.sh (compiles bench/headroom/headroom.cpp at run time)
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential g++ git ca-certificates autoconf automake libtool python3 time \
    && rm -rf /var/lib/apt/lists/*

ARG CUDD_COMMIT=f54f533303640afd5dbe47a05ebeabb3066f2a25
RUN git clone https://github.com/ivmai/cudd.git /tmp/cudd \
 && cd /tmp/cudd && git checkout --detach ${CUDD_COMMIT} \
 && test "$(git rev-parse HEAD)" = "${CUDD_COMMIT}" \
 && autoreconf -fi \
 && ./configure --prefix=/opt/cudd CFLAGS="-O3" CXXFLAGS="-O3" \
 && make -j4 && make install \
 && echo "${CUDD_COMMIT}" > /opt/cudd/COMMIT \
 && cd / && rm -rf /tmp/cudd

ENV CUDD_DIR=/opt/cudd
WORKDIR /work
