# Third-party components

VibeFTA itself: Apache-2.0 (`LICENSE`); its results and experiment data: CC BY 4.0 (`LICENSE-DATA.md`).
All components below that are built into VibeFTA are permissive (MIT, BSD-3-Clause) and compatible with Apache-2.0.

| Component | Version | Licence | Use |
|---|---|---|---|
| yyjson | 0.10.0 | MIT | JSON reader (core) |
| pugixml | 1.14 | MIT | Open-PSA XML reader (core) |
| CLI11 | 2.4.2 | BSD-3-Clause | command line parsing (CLI) |
| doctest | 2.4.11 | MIT | unit tests |
| Aralia fault trees (`tests/models/aralia`) | dataset v2.0.0 | CC-BY-SA-4.0 | test and benchmark models (see LICENSE in that folder) |

Benchmark competitors (not distributed, built in Docker images, see `docker/`):
SCRAM 0.16.2 (GPL-3.0, Debian package), Storm-dft 2.0.0 (GPL-3.0, official image),
Coyan (MIT) and GPMC (MIT) built from source. External benchmark data is fetched separately
(`benchmarks/external/`, not committed).

Optional BDD engines for the BDD-library comparison (`--bdd-engine`, docs/ENGINES.md; not
distributed, not part of the default build, built from source in `docker/engines.Dockerfile`):
CUDD 3.0.0 (BSD-3-Clause), Sylvan 1.9.4 with Lace 1.5.3 (Apache-2.0), OxiDD 0.13.0 (MIT OR
Apache-2.0), BuDDy 2.4 (BuDDy licence: permissive, copyright notice must be kept). Only their
documented C APIs are called; no code is copied.
