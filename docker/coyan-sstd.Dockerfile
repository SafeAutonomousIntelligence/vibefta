# Coyan + SharpSAT-TD (Korhonen & Jarvisalo, MIT; https://github.com/Laakeri/sharpsat-td) as an alternative
# weighted model counter back-end for Coyan, for benchmarking (asked for by Coyan's author). Built on top of
# fta-bench-coyan (docker/coyan.Dockerfile; Coyan 089c79b + GPMC e747b54).
# Build (legacy builder, which honours --cpuset-cpus/--memory):
#   DOCKER_BUILDKIT=0 docker build --cpuset-cpus 1-3 --memory 6g -t fta-bench-coyan-sstd -f docker/coyan-sstd.Dockerfile docker
# Run (from any writable working directory):
#   /opt/sharpsat-td/coyan-sstd-run solve --input X.dft --solver-path /opt/sharpsat-td/sharpSAT --timepoint 1 --timeout-s N
#
# Unlike d4 and Ganak, SharpSAT-TD needs no adapter: Coyan has its own SharpSAT-TD driver (coyan_fta/src/solver.rs,
# SharpsatTDSolver, chosen when --solver-path contains "sharpsat"). Coyan writes the weighted CNF (MC21) to
# ./.tmp/<5 random chars>, runs
#   timeout -s KILL <timeout-s>s /opt/sharpsat-td/sharpSAT -WE -decot 2 -decow 1 -tmpdir .tmp -prec 20 -cs 3500 ./.tmp/<f>
# (its own fixed flags; -cs = Coyan's --max-cache-size, default 3500) and parses "c s exact arb float <v>".
# What Coyan's driver takes for granted, and coyan-sstd/coyan-sstd-run provides before it starts coyan-cli
# unchanged: the directory .tmp in the working directory, and FlowCutter as ./flow_cutter_pace17 there
# (SharpSAT-TD runs it from its working directory; upstream README).
# SharpSAT-TD: the repository's own build (setupdev.sh), unmodified; -WE counts with MPFR at the library default
# precision (53 bits; the code sets none). Commit recorded in /opt/sharpsat-td.commit. CMake 4 needs
# CMAKE_POLICY_VERSION_MINIMUM for the old cmake_minimum_required() line (as for GPMC and d4); no source change.
FROM fta-bench-coyan
ARG SHARPSAT_TD_COMMIT=0c234c11b77115bad89484e80e1d2fc95dd42317
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN export CMAKE_POLICY_VERSION_MINIMUM=3.5 \
 && git clone https://github.com/Laakeri/sharpsat-td /opt/sharpsat-td-src && cd /opt/sharpsat-td-src \
 && git checkout -q $SHARPSAT_TD_COMMIT \
 && git rev-parse HEAD > /opt/sharpsat-td.commit && test "$(cat /opt/sharpsat-td.commit)" = "$SHARPSAT_TD_COMMIT" \
 && ./setupdev.sh > /opt/sharpsat-td.build.log 2>&1 \
 && mkdir -p /opt/sharpsat-td && cp bin/sharpSAT bin/flow_cutter_pace17 /opt/sharpsat-td/ \
 && ls -la /opt/sharpsat-td
COPY coyan-sstd/coyan-sstd-run /opt/sharpsat-td/coyan-sstd-run
RUN chmod 755 /opt/sharpsat-td/coyan-sstd-run
