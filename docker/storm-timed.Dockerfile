# storm-timed: phase-timed twin of `storm-dft --bdd` (bench/storm_timed/storm_timed.cpp), linked against the
# Storm 2.0.0 libraries and headers installed in the base image (/usr/local/lib/libstorm*.so,
# /usr/local/include/storm, /usr/local/lib/cmake/storm). The three settings modules of the storm-dft CLI
# (DftIOSettings, FaultTreeSettings, DftGspnSettings) are not installed by Storm, so they are compiled from the
# Storm 2.0.0 tag (only src/storm-dft-cli is checked out, so no installed header is shadowed).
# Build (legacy builder, which honours --cpuset-cpus; the context is bench/storm_timed):
#   DOCKER_BUILDKIT=0 docker build --cpuset-cpus 4-9 --memory 3g -t fta-bench-storm-timed \
#       -f docker/storm-timed.Dockerfile bench/storm_timed
# Run: same arguments as storm-dft, e.g.
#   storm-timed -dft X.dft --timebound 1 --bdd --sylvan:threads 1
FROM fta-bench-coyan
ARG STORM_COMMIT=44567cd73fd907f963248fe3652022fba4524869
RUN git clone -q --depth 1 --branch 2.0.0 --filter=blob:none --sparse https://github.com/moves-rwth/storm /opt/storm-src \
 && cd /opt/storm-src && git sparse-checkout set src/storm-dft-cli \
 && test "$(git rev-parse HEAD)" = "$STORM_COMMIT"
COPY storm_timed.cpp /opt/storm-timed/storm_timed.cpp
RUN cd /opt/storm-timed && printf '%s\n' \
    'cmake_minimum_required(VERSION 3.23)' \
    'project(storm_timed CXX)' \
    'find_package(storm REQUIRED)' \
    'set(CLI /opt/storm-src/src/storm-dft-cli/settings/modules)' \
    'add_executable(storm-timed storm_timed.cpp ${CLI}/DftGspnSettings.cpp ${CLI}/DftIOSettings.cpp ${CLI}/FaultTreeSettings.cpp)' \
    'target_include_directories(storm-timed PRIVATE /opt/storm-src/src)' \
    'target_link_libraries(storm-timed storm-dft storm-cli-utilities)' \
    'set_target_properties(storm-timed PROPERTIES CXX_STANDARD 20)' > CMakeLists.txt \
 && cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -Wno-dev > /dev/null && cmake --build build -j4 \
 && cp build/storm-timed /usr/local/bin/storm-timed && storm-timed --version > /dev/null
