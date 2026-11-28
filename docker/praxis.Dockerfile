# OpenPRA PRAXIS ("PRA eXecution and Insight System", Rust; Rasheeq, Earthperson, Diaconeasa et al.)
# built from source for benchmarking. Pinned commit of https://github.com/openpra-org/openpra-monorepo
# (apps/solvers/praxis + its path dependency apps/solvers/tensorbayes). The Rust version is the one pinned
# by apps/solvers/rust-toolchain.toml (1.93.0). CPU-only release build (no gpu/cuda/wgpu features).
# Upstream ships no Cargo.lock. The crate versions are pinned by docker/praxis/Cargo.lock = the lock file
# resolved by the Mac build of 2026-11-05 (built with --locked; copied to /opt/praxis.Cargo.lock).
# Build: docker build -t fta-bench-praxis -f docker/praxis.Dockerfile docker
FROM rust:1.93.0-bookworm
ARG COMMIT=b7eaeb3651311d4acd62c576b6d7ddd6e78420f6
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates g++ python3 \
 && rm -rf /var/lib/apt/lists/*
RUN git init -q /opt/openpra && cd /opt/openpra && git remote add origin https://github.com/openpra-org/openpra-monorepo \
 && git sparse-checkout set --no-cone /apps/solvers/praxis/ /apps/solvers/tensorbayes/ /apps/solvers/rust-toolchain.toml \
 && git fetch -q --depth 1 origin $COMMIT && git checkout -q FETCH_HEAD \
 && git rev-parse HEAD > /opt/praxis.commit
COPY praxis/Cargo.lock /opt/openpra/apps/solvers/praxis/Cargo.lock
RUN cd /opt/openpra/apps/solvers/praxis && rustc --version > /opt/praxis.rustc \
 && cargo build --release --locked \
 && cp Cargo.lock /opt/praxis.Cargo.lock \
 && install -m 755 target/release/praxis-cli /usr/local/bin/praxis-cli \
 && rm -rf target ~/.cargo/registry/cache
WORKDIR /work
