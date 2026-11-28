# Fault-tree BDD trace replay drivers (docs/BDD_TRACES.md), one per library, native APIs.
# Built in the vibefta-bddreplay image (docker/bddreplay.Dockerfile) with the same compiler and
# flags for every C/C++ driver: clang-18, -O3 -DNDEBUG -ffp-contract=off (as VibeFTA's release
# build). The libraries are the static builds of the image (CUDD_DIR, SYLVAN_DIR, BUDDY_DIR).
#   cmake -S bench/bddreplay -B build/bddreplay -G Ninja && cmake --build build/bddreplay
cmake_minimum_required(VERSION 3.22)
project(bddreplay C CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_C_STANDARD 11)
set(CMAKE_BUILD_TYPE Release)
set(CMAKE_C_FLAGS_RELEASE "-O3 -DNDEBUG")
set(CMAKE_CXX_FLAGS_RELEASE "-O3 -DNDEBUG")
add_compile_options(-ffp-contract=off -fno-fast-math)
set(ROOT ${CMAKE_CURRENT_SOURCE_DIR}/../..)

# VibeFTA's own package: bdd.cpp only
add_executable(replay-own own.cpp ${ROOT}/core/src/bdd.cpp)
target_include_directories(replay-own PRIVATE ${ROOT}/core/include)

if(DEFINED ENV{CUDD_DIR})
  add_executable(replay-cudd cudd.cpp)
  target_include_directories(replay-cudd PRIVATE $ENV{CUDD_DIR}/include)
  target_link_libraries(replay-cudd PRIVATE $ENV{CUDD_DIR}/lib/libcudd.a m)
endif()

if(DEFINED ENV{BUDDY_DIR})
  add_executable(replay-buddy buddy.cpp)
  target_link_libraries(replay-buddy PRIVATE $ENV{BUDDY_DIR}/lib/libbuddy.a m)
endif()

if(DEFINED ENV{SYLVAN_DIR})
  set(SY $ENV{SYLVAN_DIR})
  add_executable(replay-sylvan sylvan.cpp sylvan_ops.c)
  set_source_files_properties(sylvan_ops.c PROPERTIES COMPILE_OPTIONS "-w")
  target_include_directories(replay-sylvan PRIVATE ${SY}/src ${SY}/build/_deps/lace-src/src ${SY}/build/_deps/lace-build)
  target_link_libraries(replay-sylvan PRIVATE ${SY}/build/src/lib/libsylvan.a ${SY}/build/_deps/lace-build/lib/liblace.a
                        pthread m)
endif()

if(DEFINED ENV{ADIAR_SRC})
  add_subdirectory($ENV{ADIAR_SRC} adiar EXCLUDE_FROM_ALL)
  add_executable(replay-adiar adiar.cpp)
  target_link_libraries(replay-adiar PRIVATE adiar)
endif()
