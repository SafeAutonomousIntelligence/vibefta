# xSAP 1.5.0 -- eXtended Safety Analysis Platform (FBK Trento: M. Bozzano, A. Cimatti, A. Griggio,
#   C. Mattarei, S. Tonetta et al.), https://xsap.fbk.eu ; model-checking-based (nuXmv) safety
#   assessment: fault trees / minimal cut sets / probabilities via BDD, BMC, IC3, MathSAT engines.
#   B. Bittner et al., "The xSAP Safety Analysis Platform", TACAS 2016.
# Used strictly as a BLACK BOX: we only run xSAP-linux64 / its documented scripts and read the
# documented outputs (licence: academic / non-commercial use only; no modification, no
# redistribution, no reverse engineering).
#
# Because redistribution is forbidden, the tarball is NOT in git and NOT downloaded here
# automatically: every user must accept the licence and download it personally from
#   https://xsap.fbk.eu/download.html   (file xSAP-1.5.0.tar.gz, released 2023-10-25)
# and place it in tools-src/xsap/ (gitignored). The build checks the SHA-256 below
# (verified 2026-11-06 against a fresh official download).
#
# build: docker build --platform linux/amd64 -t fta-bench-xsap -f docker/xsap.Dockerfile tools-src/xsap
# Linux x86-64 only: on arm64 hosts this runs under emulation, so timings from it are not meaningful there.
#
# Layout:  /opt/xsap/xSAP/bin/xSAP-linux64   (also on PATH as `xsap`)
#          /opt/xsap/xSAP/scripts/*.py        (compute_ft.py, ...; python3)
# Our FT->SMV converter and runner live in bench/xsap/ (mounted at /work).
FROM --platform=linux/amd64 ubuntu:22.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      python3 python3-lxml python3-future cpp m4 ca-certificates time \
 && rm -rf /var/lib/apt/lists/*
ARG XSAP_TGZ_SHA256=721a7aa3a4276a45122b510065c689f9f4979a2bba730cd897261163fa3d7b8d
COPY xSAP-1.5.0.tar.gz /tmp/xSAP-1.5.0.tar.gz
RUN set -eu; echo "$XSAP_TGZ_SHA256  /tmp/xSAP-1.5.0.tar.gz" | sha256sum -c - \
 && mkdir -p /opt/xsap && tar xzf /tmp/xSAP-1.5.0.tar.gz -C /opt/xsap --strip-components=1 \
      xSAP-1.5.0/xSAP \
 && rm /tmp/xSAP-1.5.0.tar.gz \
 && rm -f /opt/xsap/xSAP/bin/*.dll /opt/xsap/xSAP/bin/*.exe \
 && chmod 755 /opt/xsap/xSAP/bin/xSAP-linux64 \
 && ln -s /opt/xsap/xSAP/bin/xSAP-linux64 /usr/local/bin/xsap \
 && sha256sum /opt/xsap/xSAP/bin/xSAP-linux64 > /opt/xsap/SHA256SUMS
# xSAP looks up the C preprocessor (used by scripts/*.py via "-pre cpp") through $CPP
ENV XSAP_HOME=/opt/xsap/xSAP CPP=cpp
WORKDIR /work
