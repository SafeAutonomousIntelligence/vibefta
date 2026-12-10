# Third-party components

VibeFTA itself: Apache-2.0 (`LICENSE`); its results and experiment data: CC BY 4.0 (`LICENSE-DATA.md`).
All components below that are built into VibeFTA are permissive (MIT, ISC, BSD-3-Clause) and compatible with
Apache-2.0.

## Built into VibeFTA (included in `third_party/` or installed by `npm install`)

| Component | Version | Licence | Use |
|---|---|---|---|
| yyjson | 0.10.0 | MIT | JSON reader (core) |
| pugixml | 1.14 | MIT | Open-PSA XML reader (core) |
| CLI11 | 2.4.2 | BSD-3-Clause | command line parsing (CLI) |
| doctest | 2.4.11 | MIT | unit tests |
| React, react-dom | 18.3.1 | MIT | web editor (`web/`) |
| zustand | 4.5.5 | MIT | web editor state |
| d3-hierarchy | 3.1.2 | ISC | web editor tree layout |
| Aralia fault trees (`tests/models/aralia`) | dataset v2.0.0 | CC-BY-SA-4.0 | test and benchmark models (see LICENSE in that folder) |

The web editor's development tools (Vite, TypeScript, vitest and their dependencies) are listed with their
licences in `web/package-lock.json`; they are not part of the built editor.

## Compared tools (benchmark only; not distributed, built or downloaded by the files in `docker/`)

| Tool | Version | Licence | Image |
|---|---|---|---|
| SCRAM | 0.16.2 (Debian package) | GPL-3.0 | `docker/scram.Dockerfile` |
| SCRAM-CPP | openpra-org/openpra-monorepo, `apps/solvers/scram`, pinned commit | MIT (upstream LICENSE) | `docker/scram-cpp.Dockerfile` |
| PRAXIS | openpra-org/openpra-monorepo, `apps/solvers/praxis`, pinned commit | MIT | `docker/praxis.Dockerfile` |
| Storm-dft | 2.0.0 (official image; `bench/storm_timed/` calls its API to time its steps) | GPL-3.0 | `docker/storm-timed.Dockerfile` |
| Coyan | pinned commit | MIT | `docker/coyan.Dockerfile` |
| GPMC (Coyan's default model counter) | pinned commit | MIT | `docker/coyan.Dockerfile` |
| d4 (d4v2, model counter for Coyan) | pinned commit | LGPL | `docker/coyan-d4.Dockerfile` |
| Ganak (model counter for Coyan) | pinned commit | MIT | `docker/coyan-ganak.Dockerfile` |
| DFTCalc with DFTRES | pinned commits | MIT (DFTCalc), GPL-3.0 (DFTRES) | `docker/dftcalc.Dockerfile` |
| XFTA | 2.0.1 | freeware, closed source (XFTA licence: use and redistribution allowed) | `docker/xfta.Dockerfile` |
| xSAP | 1.5.0 | academic, non-commercial use; each user downloads it | `docker/xsap.Dockerfile` |

The pinned versions and commits are in the Dockerfiles. External benchmark data is fetched separately
(`scripts/fetch_benchmarks.py`, into `benchmarks/external/`, not included).

## Optional BDD libraries (BDD-library comparison only; not part of the default build)

Built from source in `docker/engines.Dockerfile` and `docker/bddreplay.Dockerfile` (`--bdd-engine`,
`docs/ENGINES.md`, `docs/BDD_TRACES.md`): CUDD 3.0.0 (BSD-3-Clause), Sylvan 1.9.4 with Lace 1.5.3 (Apache-2.0),
OxiDD 0.13.0 (MIT OR Apache-2.0), BuDDy 2.4 (BuDDy licence: permissive, copyright notice must be kept), Adiar
2.1.1 (MIT; depends on TPIE, LGPL-3.0, and Boost). Only their documented APIs are called; no code is copied.
