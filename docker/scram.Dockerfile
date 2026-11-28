# SCRAM 0.16.2 (Debian package, arm64 + amd64) for benchmarking
FROM debian:bookworm
RUN apt-get update && apt-get install -y --no-install-recommends scram python3 && rm -rf /var/lib/apt/lists/*
