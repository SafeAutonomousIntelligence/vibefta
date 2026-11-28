# VibeFTA with external BDD engines (BDD-library comparison, docs/ENGINES.md).
# Everything else (input, preprocessing, modules, variable orders, evaluation) is VibeFTA's own code;
# only the per-module BDD build (core/src/circuit.cpp, build_module) runs on the selected library.
#
# Build:  docker build --cpuset-cpus 4-9 --memory 3g -f docker/engines.Dockerfile -t vibefta-engines docker
# Use:    docker run --rm -v "$PWD":/work -w /work vibefta-engines \
#           bash -c 'cmake --preset engines && cmake --build --preset engines'
#
# Pinned versions (C/C++ libraries compiled with the same clang-18 -O3 as VibeFTA's release build):
#   CUDD 3.0.0     BSD-3-Clause       github.com/ivmai/cudd       tag cudd-3.0.0 = f54f533303640afd5dbe47a05ebeabb3066f2a25
#   Sylvan 1.9.4   Apache-2.0         github.com/trolando/sylvan  tag v1.9.4     = 0e60094f31f94afa57e7e18b20f9648e4f76c556
#     + Lace 1.5.3 Apache-2.0         github.com/trolando/lace    tag v1.5.3     = 0ece9a37bf28122ad079dd08c4163a98cb753919
#   OxiDD 0.13.0   MIT OR Apache-2.0  github.com/OxiDD/oxidd      tag v0.13.0    = 1edfce7d7e78282500f6ea2cce885672135d2297
#     (Rust 1.91.0, C API crate oxidd-ffi-c, default features, cbindgen 0.29.0)
#   BuDDy 2.4      BuDDy licence (permissive, keep notice)
#                                     github.com/SSoelvsten/BuDDy commit 5aca063a4b2e90352480f3dd24daeb6dbefa2d33
FROM fta-dev

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends autoconf automake libtool pkg-config \
    && rm -rf /var/lib/apt/lists/*

ENV CC=clang CXX=clang++

# ---- CUDD
ARG CUDD_COMMIT=f54f533303640afd5dbe47a05ebeabb3066f2a25
RUN git clone -q https://github.com/ivmai/cudd.git /tmp/cudd \
 && cd /tmp/cudd && git checkout -q --detach ${CUDD_COMMIT} \
 && test "$(git rev-parse HEAD)" = "${CUDD_COMMIT}" \
 && autoreconf -fi >/dev/null 2>&1 \
 && ./configure --prefix=/opt/cudd CFLAGS="-O3" CXXFLAGS="-O3" >/dev/null \
 && make -j4 >/dev/null && make install >/dev/null \
 && cp LICENSE /opt/cudd/LICENSE && echo "${CUDD_COMMIT}" > /opt/cudd/COMMIT \
 && cd / && rm -rf /tmp/cudd

# ---- Sylvan (fetches Lace v1.5.3 itself via FetchContent; the build tree is kept as the install)
ARG SYLVAN_COMMIT=0e60094f31f94afa57e7e18b20f9648e4f76c556
RUN git clone -q https://github.com/trolando/sylvan.git /opt/sylvan \
 && cd /opt/sylvan && git checkout -q --detach ${SYLVAN_COMMIT} \
 && cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DSYLVAN_BUILD_TESTS=OFF \
      -DSYLVAN_BUILD_EXAMPLES=OFF -DSYLVAN_BUILD_DOCS=OFF -DSYLVAN_GMP=OFF -DSYLVAN_STATS=OFF > /opt/sylvan/configure.log \
 && cmake --build build >/dev/null \
 && (cd build/_deps/lace-src && echo "sylvan ${SYLVAN_COMMIT} lace $(git rev-parse HEAD)") > /opt/sylvan/COMMIT \
 && find build -name '*.a' -o -name 'lace_config.h' -o -name 'sylvan_config.h' | sort > /opt/sylvan/FILES \
 && cat /opt/sylvan/COMMIT /opt/sylvan/FILES

# ---- BuDDy
ARG BUDDY_COMMIT=5aca063a4b2e90352480f3dd24daeb6dbefa2d33
RUN git clone -q https://github.com/SSoelvsten/BuDDy.git /tmp/buddy \
 && cd /tmp/buddy && git checkout -q --detach ${BUDDY_COMMIT} \
 && (sed -i "/add_subdirectory *(examples/d" CMakeLists.txt; cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON >/dev/null) \
 && cmake --build build >/dev/null \
 && mkdir -p /opt/buddy/lib /opt/buddy/include \
 && find build -name 'libbuddy*.a' -exec cp {} /opt/buddy/lib/libbuddy.a \; \
 && cp src/bdd.h /opt/buddy/include/ \
 && cp LICENSE.md /opt/buddy/LICENSE.md && echo "${BUDDY_COMMIT}" > /opt/buddy/COMMIT \
 && cd / && rm -rf /tmp/buddy

# ---- Rust toolchain + OxiDD (C API)
ENV RUSTUP_HOME=/opt/rustup CARGO_HOME=/opt/cargo PATH=/opt/cargo/bin:$PATH
RUN curl -fsSL https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain 1.91.0 >/dev/null \
 && cargo install --locked cbindgen --version 0.29.0 >/dev/null 2>&1 \
 && rustc --version && cbindgen --version
ARG OXIDD_COMMIT=1edfce7d7e78282500f6ea2cce885672135d2297
RUN git clone -q https://github.com/OxiDD/oxidd.git /tmp/oxidd \
 && cd /tmp/oxidd && git checkout -q --detach ${OXIDD_COMMIT} \
 && cargo build --locked --release -p oxidd-ffi-c >/dev/null 2>&1 \
 && mkdir -p /opt/oxidd/lib /opt/oxidd/include/oxidd \
 && cp target/release/liboxidd_ffi_c.a /opt/oxidd/lib/ \
 && cbindgen --config crates/oxidd-ffi-c/cbindgen.toml --crate oxidd-ffi-c -o /opt/oxidd/include/oxidd/capi.h \
 && echo '/* OXIDD_COMPAT_ENABLE_TL_EXPECTED: C API only (bindings/cpp/config.h.in) */' > /opt/oxidd/include/oxidd/config.h \
 && cp LICENSE-MIT LICENSE-APACHE /opt/oxidd/ && echo "${OXIDD_COMMIT}" > /opt/oxidd/COMMIT \
 && cd / && rm -rf /tmp/oxidd

ENV CUDD_DIR=/opt/cudd SYLVAN_DIR=/opt/sylvan BUDDY_DIR=/opt/buddy OXIDD_DIR=/opt/oxidd
WORKDIR /work
