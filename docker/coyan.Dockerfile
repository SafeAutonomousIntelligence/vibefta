# Coyan (MIT) + GPMC (MIT) built from source, for benchmarking (pinned commits recorded at build time)
# Pins (2026-11-25, for the x86 server build): the Storm 2.0.0 base image by digest and the Coyan / GPMC
# commits that the Mac image of 2026-11-05 was built from (then master HEADs; recorded in /opt/*.commit).
ARG STORM_IMAGE=movesrwth/storm@sha256:c467c356ebef9d17eb33a7fbccb09e8b746fc0a608125e0be983b394dd17c334
FROM ${STORM_IMAGE}
ARG GPMC_COMMIT=e747b54e77206bbe860ae0d5199f657f7d3cae1c
ARG COYAN_COMMIT=089c79bc5a0b22e2d48d16ca7d456535ab0dca28
RUN apt-get update && apt-get install -y --no-install-recommends git cargo rustc build-essential cmake \
        libgmp-dev libmpfr-dev zlib1g-dev python3 ca-certificates && rm -rf /var/lib/apt/lists/*
# the original GPMC (CLI with -mode=, as used by Coyan and its published results).
# Patch: the x87 FPU control-word code is guarded to x86 (no effect on the algorithm; needed on arm64).
RUN git clone https://git.trs.css.i.nagoya-u.ac.jp/k-hasimt/GPMC /opt/gpmc && cd /opt/gpmc && git checkout -q $GPMC_COMMIT \
 && git rev-parse HEAD > /opt/gpmc.commit && test "$(cat /opt/gpmc.commit)" = "$GPMC_COMMIT" \
 && sed -i 's/#if defined(__linux__)/#if defined(__linux__) \&\& (defined(__i386__) || defined(__x86_64__))/' core/Main.cc \
 && mkdir -p build bin && cd build && cmake -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_VERSION_MINIMUM=3.5 .. && make -j4 && cp gpmc ../bin/
RUN git clone https://github.com/NazaGara/Coyan /opt/coyan && cd /opt/coyan && git checkout -q $COYAN_COMMIT \
 && git rev-parse HEAD > /opt/coyan.commit && test "$(cat /opt/coyan.commit)" = "$COYAN_COMMIT" \
 && cargo build --release && ls target/release
