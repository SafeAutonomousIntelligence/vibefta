# Coyan + d4 (d4v2, CRIL Univ. Artois/CNRS, LGPL) as an alternative weighted model counter back-end
# for Coyan, for benchmarking. Built on top of fta-bench-coyan (docker/coyan.Dockerfile).
# Build (legacy builder, which honours --cpuset-cpus):
#   DOCKER_BUILDKIT=0 docker build --cpuset-cpus 4-9 -t fta-bench-coyan-d4 -f docker/coyan-d4.Dockerfile docker
# Run:
#   coyan-cli solve --input X.dft --solver-path /opt/d4/d4-gpmc-iface --timepoint 1 --timeout-s N
#
# Coyan has no d4 driver; it selects its driver by a substring of --solver-path (sharpsat|addmc|gpmc|dmc).
# coyan-d4/d4-gpmc-iface is a tiny adapter that speaks the GPMC protocol (the same Coyan code path
# as the GPMC baseline): CNF on stdin, prints "c s exact double prob <value>". d4 itself is unmodified
# and runs with default options (single-threaded, GMP arbitrary-precision float weights).
#
# PaToH (closed-source hypergraph partitioner; x86-64 binary only; libpatoh.a is not in the d4v2 repo)
# is replaced by coyan-d4/patoh_stub.c, which aborts if called. d4 calls PaToH only for
# --partialOrder-heuristic-tree-decomposition tree-partition; the default (tree-width via FlowCutter)
# never touches it, so the stub does not change d4's algorithm.
FROM fta-bench-coyan
ARG D4_COMMIT=15eff31962466804a48374826b9e5a746fc2766e
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends ninja-build libboost-program-options-dev \
    && rm -rf /var/lib/apt/lists/*
RUN git clone https://github.com/crillab/d4v2 /opt/d4src && cd /opt/d4src && git checkout -q $D4_COMMIT \
 && git rev-parse HEAD > /opt/d4.commit && test "$(cat /opt/d4.commit)" = "$D4_COMMIT"
COPY coyan-d4/patoh_stub.c /opt/d4src/3rdParty/patoh/patoh_stub.c
# Patch (as for GPMC in coyan.Dockerfile): the x87 FPU control-word code in glucose's stand-alone main()
# (not used by d4, which links glucose as a library) is guarded to x86 so it compiles on arm64.
# Upstream recipe = demo/counter/build.sh: ../../build.sh (flowCutter, glucose, bipe, libd4 at -O3), then
# `make` of the counter; run as two steps so a failure of the first stops the build. CMake 4 needs
# CMAKE_POLICY_VERSION_MINIMUM for the old cmake_minimum_required() lines (as for GPMC).
RUN export CMAKE_POLICY_VERSION_MINIMUM=3.5 && cd /opt/d4src && grep -rl '_FPU_EXTENDED' 3rdParty | xargs sed -i \
        's/#if defined(__linux__)$/#if defined(__linux__) \&\& (defined(__i386__) || defined(__x86_64__))/' \
 && cd 3rdParty/patoh && gcc -O2 -c patoh_stub.c -o patoh_stub.o && ar rcs libpatoh.a patoh_stub.o \
 && cd /opt/d4src && ./build.sh && cd demo/counter && make -j \
 && mkdir -p /opt/d4 && cp build/counter /opt/d4/d4 && /opt/d4/d4 --help > /dev/null
COPY coyan-d4/d4-gpmc-iface /opt/d4/d4-gpmc-iface
RUN chmod +x /opt/d4/d4-gpmc-iface
