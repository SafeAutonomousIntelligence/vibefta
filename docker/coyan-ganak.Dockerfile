# Coyan + Ganak (meelgroup, MIT; winner of the 2024 and 2025 Model Counting Competitions) as an alternative
# weighted model counter back-end for Coyan, for benchmarking. Built on top of fta-bench-coyan
# (docker/coyan.Dockerfile).
# Build (legacy builder, which honours --cpuset-cpus/--memory):
#   DOCKER_BUILDKIT=0 docker build --cpuset-cpus 4-9 --memory 6g -t fta-bench-coyan-ganak -f docker/coyan-ganak.Dockerfile docker
# Run:
#   coyan-cli solve --input X.dft --solver-path /opt/ganak/ganak-gpmc-iface --timepoint 1 --timeout-s N
#
# Coyan has no Ganak driver; it selects its driver by a substring of --solver-path (sharpsat|addmc|gpmc|dmc).
# coyan-ganak/ganak-gpmc-iface is a tiny adapter that speaks the GPMC protocol (the same Coyan code path as
# the GPMC baseline): CNF on stdin, prints "c s exact double prob <value>". Ganak itself is unmodified and
# runs in exact rational (--mode 1), non-probabilistic (--prob 0), single-threaded (--threads 1) mode.
#
# Ganak's CMake fetches its dependencies (CryptoMiniSat, Arjun, ApproxMC, TreeDecomp, CaDiCaL, CaDiBack, SBVA)
# from their master branches at configure time. To pin them, they are cloned here at fixed commits (the
# master HEADs Ganak's CI built against at the pinned Ganak commit) and handed to FetchContent via
# FETCHCONTENT_SOURCE_DIR_<NAME>; FETCHCONTENT_FULLY_DISCONNECTED=ON makes any other download fail loudly.
# All commits are recorded in /opt/ganak.commit.
FROM fta-bench-coyan
ARG GANAK_COMMIT=b4ca02f78301aadeb7fa9acb5ed1524dc3fa0281
ARG CMS_COMMIT=ed61e2170ab8d86a69c7cd99ae09059414fa0e0a
ARG ARJUN_COMMIT=6055b495309714240f3ac85e60df10d1f93f8017
ARG APPROXMC_COMMIT=ccbadb1cc2a365d98b6844dcbb1c00efa2f81470
ARG TREEDECOMP_COMMIT=0495b40c220b0b97a0d7c8e8d86480b4060476a8
ARG CADICAL_COMMIT=818c9562f114b315a9246ced943b66b60b38e8fb
ARG CADIBACK_COMMIT=445ddc2f2b5e54421af64e0652c2eb8444175322
ARG SBVA_COMMIT=bf157b1fea71c155251d2991b5fe0de37c57efba
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN apt-get update && apt-get install -y --no-install-recommends pkg-config libflint-dev \
    && rm -rf /var/lib/apt/lists/*
RUN set -e; pin() { git clone -q "$1" "/opt/ganak-src/$2"; git -C "/opt/ganak-src/$2" checkout -q "$3"; \
        test "$(git -C /opt/ganak-src/$2 rev-parse HEAD)" = "$3"; echo "$2 $3 $1" >> /opt/ganak.commit; }; \
    pin https://github.com/meelgroup/ganak        ganak         $GANAK_COMMIT; \
    pin https://github.com/msoos/cryptominisat    cryptominisat $CMS_COMMIT; \
    pin https://github.com/meelgroup/arjun        arjun         $ARJUN_COMMIT; \
    pin https://github.com/meelgroup/ApproxMC     approxmc      $APPROXMC_COMMIT; \
    pin https://github.com/meelgroup/treedecomp   treedecomp    $TREEDECOMP_COMMIT; \
    pin https://github.com/meelgroup/cadical      cadical       $CADICAL_COMMIT; \
    pin https://github.com/meelgroup/cadiback     cadiback      $CADIBACK_COMMIT; \
    pin https://github.com/meelgroup/SBVA         sbva          $SBVA_COMMIT; \
    cat /opt/ganak.commit
# Release build (-O3); internal libraries static (BUILD_SHARED_LIBS=OFF), system GMP/MPFR/FLINT shared.
# The base image (movesrwth/storm) has a stale /usr/local/lib/pkgconfig/mpfr.pc pointing to a deleted cvc5
# build tree, and Ganak's CMake puts /usr/local/lib/pkgconfig first; it is moved aside for the configure
# step only (and restored), so pkg-config finds Ubuntu's mpfr.pc (libmpfr-dev).
# The pinned dependency clones are siblings of the Ganak source, so Ganak/ApproxMC take CryptoMiniSat and
# Arjun via their "sibling repo" branch (CMake then warns that some FETCHCONTENT_SOURCE_DIR_* are unused).
RUN S=/opt/ganak-src && P=/usr/local/lib/pkgconfig/mpfr.pc && mv $P $P.stale && cmake -S $S/ganak -B $S/build -DCMAKE_BUILD_TYPE=Release \
        -DBUILD_SHARED_LIBS=OFF -DSTATIC_BINARY=OFF -DENABLE_TESTING=OFF \
        -DFETCHCONTENT_FULLY_DISCONNECTED=ON \
        -DFETCHCONTENT_SOURCE_DIR_CRYPTOMINISAT5=$S/cryptominisat -DFETCHCONTENT_SOURCE_DIR_ARJUN=$S/arjun \
        -DFETCHCONTENT_SOURCE_DIR_APPROXMC=$S/approxmc -DFETCHCONTENT_SOURCE_DIR_TREEDECOMP=$S/treedecomp \
        -DFETCHCONTENT_SOURCE_DIR_CADICAL=$S/cadical -DFETCHCONTENT_SOURCE_DIR_CADIBACK=$S/cadiback \
        -DFETCHCONTENT_SOURCE_DIR_SBVA=$S/sbva \
 && mv $P.stale $P && cmake --build $S/build -j6 \
 && mkdir -p /opt/ganak && cp $S/build/ganak /opt/ganak/ganak && /opt/ganak/ganak --version
COPY coyan-ganak/mpq2dec.c /opt/ganak/mpq2dec.c
RUN gcc -O2 -o /opt/ganak/mpq2dec /opt/ganak/mpq2dec.c -lmpfr -lgmp && test "$(echo 1/4 | /opt/ganak/mpq2dec)" = "2.5000000000000000000e-01"
COPY coyan-ganak/ganak-gpmc-iface /opt/ganak/ganak-gpmc-iface
RUN chmod +x /opt/ganak/ganak-gpmc-iface
