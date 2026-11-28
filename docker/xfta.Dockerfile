# XFTA -- Antoine Rauzy's fault tree assessment engine (freeware, closed source; AltaRica Association).
#   A. Rauzy, "Probabilistic Safety Analysis with XFTA", AltaRica Association, 2020, ISBN 978-82-692273-0-7.
#   https://www.altarica-association.org/members/arauzy/Software/XFTA/XFTA2.html
# Used strictly as a BLACK BOX: we only run xftar on scripts/models and read its documented outputs
# (XFTALicense.pdf, 09/10/2020: use and redistribution allowed; reverse engineering forbidden).
#
# The binaries are NOT stored in git: they are downloaded from the official URLs at build time and
# pinned by SHA-256 (the build fails if upstream changes them).
#   /opt/xfta/2.0.1/xftar  XFTA 2.0.1, xfta-2.0.1-linux64.tar.gz (also the binary in the Coyan and
#                          BDDs-Strike-Back artifacts, identical SHA-256)
#   /opt/xfta/2.0.2/xftar  XFTA 2.0.2, tools/xftar of AltaRica Wizard 1.4.0 (Linux, 2022-02-19)
#   /opt/xfta/XFTALicense.pdf  (identical in both archives)
# Linux x86-64 only: on arm64 hosts this runs under emulation, so timings from it are not meaningful there.
#
# build: docker build --platform linux/amd64 -t fta-bench-xfta -f docker/xfta.Dockerfile docker
FROM --platform=linux/amd64 ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl python3 \
 && rm -rf /var/lib/apt/lists/*
ARG XFTA_URL=https://www.altarica-association.org/members/arauzy/Software/XFTA/xfta-2.0.1-linux64.tar.gz
ARG XFTA_TGZ_SHA256=aae5dad3c13dd59f7262a566a6089887154c5160b5560ccc283b3e642b3ebe08
ARG XFTA_201_SHA256=20c44a1a412fd7b06b0e65af1da94b98f34e75ca484333619c1d5141ce856d5b
ARG ARW_URL=https://www.altarica-association.org/Products/Software/AltaRicaWizard/AltaRicaWizard-1.4.0-lin64-20220219-075413.tar.gz
ARG ARW_TGZ_SHA256=a81c6aabb07c66cd0d1ecc38b05edb025f0fe28c3b55689f022d18757741edac
ARG XFTA_202_SHA256=8eee782dcb7516fbec04c9a644a02da0d24ab9fcfe811f431e663b4cd2ec42c4
ARG LICENSE_SHA256=caf56ccdd8b6ca940f6f990dc4d413ed6f767c5acd062087768773382fce3d27
RUN set -eu; mkdir -p /opt/xfta/2.0.1 /opt/xfta/2.0.2 /tmp/dl; cd /tmp/dl \
 && curl -fsSL -o xfta.tgz "$XFTA_URL" && echo "$XFTA_TGZ_SHA256  xfta.tgz" | sha256sum -c - \
 && tar xzf xfta.tgz \
 && install -m 755 xfta-2.0.1-linux64/xftar /opt/xfta/2.0.1/xftar \
 && cp xfta-2.0.1-linux64/README.txt xfta-2.0.1-linux64/INSTALL.txt /opt/xfta/2.0.1/ \
 && cp xfta-2.0.1-linux64/XFTALicense.pdf /opt/xfta/XFTALicense.pdf \
 && curl -fsSL -o arw.tgz "$ARW_URL" && echo "$ARW_TGZ_SHA256  arw.tgz" | sha256sum -c - \
 && tar xzf arw.tgz AltaRicaWizard-1.4.0-lin64/tools/xftar AltaRicaWizard-1.4.0-lin64/tools/XFTALicense.pdf \
 && install -m 755 AltaRicaWizard-1.4.0-lin64/tools/xftar /opt/xfta/2.0.2/xftar \
 && printf '%s  %s\n' "$XFTA_201_SHA256" /opt/xfta/2.0.1/xftar "$XFTA_202_SHA256" /opt/xfta/2.0.2/xftar \
      "$LICENSE_SHA256" /opt/xfta/XFTALicense.pdf "$LICENSE_SHA256" AltaRicaWizard-1.4.0-lin64/tools/XFTALicense.pdf \
    | sha256sum -c - \
 && sha256sum /opt/xfta/*/xftar /opt/xfta/XFTALicense.pdf > /opt/xfta/SHA256SUMS \
 && cd / && rm -rf /tmp/dl
ENV PATH=/opt/xfta/2.0.1:$PATH
WORKDIR /work
