# DFTCalc (MIT, Univ. Twente) + DFTRES (GPL-3.0, Java) on top of the Storm 2.0.0 image, for benchmarking.
# Galileo DFT -> I/O-IMCs (dft2lntc) -> composition by DFTRES (JANI) -> Storm CTMC model checking.
# No CADP (commercial): DFTRES is the composer. Pinned commits are recorded in /opt/*.commit.
# DFTCalc commit = master after tag v1.4.1 (only build fixes for newer GCC + CI changes).
# Build: DOCKER_BUILDKIT=0 docker build --cpuset-cpus 4-9 --memory 3g -t fta-bench-dftcalc -f docker/dftcalc.Dockerfile docker
FROM movesrwth/storm:stable
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential cmake flex bison \
        libfl-dev libbison-dev libyaml-cpp-dev libgsl-dev default-jdk-headless zip unzip bc time \
        python3 ca-certificates && rm -rf /var/lib/apt/lists/*
ARG DFTRES_COMMIT=17b01c290055ed08faed83826b383abaa2223ea3
ARG DFTCALC_COMMIT=aaaa84595404f4522a6d01718f45dd953184c92a
RUN git clone https://github.com/utwente-fmt/DFTRES /opt/DFTRES && cd /opt/DFTRES && git checkout -q $DFTRES_COMMIT \
 && git rev-parse HEAD > /opt/dftres.commit && make jar && test -f DFTRES.jar
RUN git clone https://github.com/utwente-fmt/dftcalc /opt/dftcalc-src && cd /opt/dftcalc-src && git checkout -q $DFTCALC_COMMIT \
 && git rev-parse HEAD > /opt/dftcalc.commit && mkdir build && cd build \
 && cmake -DDFTROOT=/opt/dftroot -DCMAKE_POLICY_VERSION_MINIMUM=3.5 .. && make -j6 install && test -x /opt/dftroot/bin/dftcalc
# docker/dftcalc/storm: shim that merges parallel Markovian JANI edges (rates add) before calling
# Storm 2.0.0, which otherwise keeps only one of them and DFTCalc returns wrong values (see the file).
# docker/dftcalc/dftcalc-run: Galileo normalisation (quoting, comments, prob= -> lambda) + JSON with phase times.
COPY dftcalc/storm dftcalc/dftcalc-run /opt/dftcalc-bin/
RUN chmod +x /opt/dftcalc-bin/* && /opt/dftcalc-bin/storm --version | head -1
ENV DFTROOT=/opt/dftroot DFTRES=/opt/DFTRES PATH=/opt/dftcalc-bin:/opt/dftroot/bin:$PATH
