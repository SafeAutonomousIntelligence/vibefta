# Development / build / test image for fta (linux, native arch).
# Build:  docker build -f docker/dev.Dockerfile -t fta-dev docker
# Use:    docker run --rm -v "$PWD":/work -w /work fta-dev scripts/check.sh
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential g++-14 clang-18 libclang-rt-18-dev lld-18 clang-tidy-18 clang-format-18 \
        cmake ninja-build ccache git ca-certificates curl xz-utils \
        python3 python3-dev python3-pip python3-venv time \
    && rm -rf /var/lib/apt/lists/*

RUN update-alternatives --install /usr/bin/clang clang /usr/bin/clang-18 100 \
 && update-alternatives --install /usr/bin/clang++ clang++ /usr/bin/clang++-18 100 \
 && update-alternatives --install /usr/bin/clang-tidy clang-tidy /usr/bin/clang-tidy-18 100 \
 && update-alternatives --install /usr/bin/clang-format clang-format /usr/bin/clang-format-18 100 \
 && update-alternatives --install /usr/bin/g++ g++ /usr/bin/g++-14 100 \
 && update-alternatives --install /usr/bin/gcc gcc /usr/bin/gcc-14 100

# Python: oracle, generator, benchmark harness, bindings
RUN python3 -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
RUN pip install --no-cache-dir numpy==2.1.3 mpmath==1.3.0 pytest==8.3.4 nanobind==2.4.0 \
        pandas==2.2.3 matplotlib==3.9.3

# Node.js for the web editor
ARG NODE_VERSION=22.11.0
RUN ARCH=$(dpkg --print-architecture | sed 's/amd64/x64/') \
 && curl -fsSL https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${ARCH}.tar.xz \
    | tar -xJ -C /usr/local --strip-components=1

ENV CCACHE_DIR=/work/.ccache
WORKDIR /work
