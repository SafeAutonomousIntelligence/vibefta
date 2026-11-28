# VibeFTA

VibeFTA is a command-line tool for static fault tree analysis with binary decision diagrams (BDDs). It reads
Open-PSA MEF XML, Galileo (`.dft`) and its own JSON format (`docs/FORMAT.md`) and computes top-event probability,
minimal cut sets, importance measures and related quantities. The repository also contains a browser editor
(`web/`, the same engine compiled to WebAssembly) and the benchmark harness and records of the accompanying paper
(`bench/`). Design: `docs/DESIGN.md`; optional external BDD libraries: `docs/ENGINES.md`.

This is research software, provided as is, without warranty of any kind (see `LICENSE`).

## Build

Requirements: CMake >= 3.20, Ninja, clang (the presets use clang and ccache). With CMake presets:

```sh
cmake --preset release
cmake --build --preset release
./build/release/vibefta --help
```

Presets: `dev` (debug), `asan` (address and undefined-behaviour sanitizers), `release`, `engines` (optional BDD
libraries, built in `docker/engines.Dockerfile`). With Docker instead of a local toolchain:

```sh
docker build -f docker/dev.Dockerfile -t fta-dev docker
docker run --rm -v "$PWD":/work -w /work fta-dev sh -c 'cmake --preset release && cmake --build --preset release'
```

## Run

```sh
./build/release/vibefta validate tests/models/aralia/chinese.xml
./build/release/vibefta analyze tests/models/aralia/chinese.xml --task probability,importance --format text
./build/release/vibefta analyze --help
```

## Tests

```sh
docker run --rm -v "$PWD":/work -w /work fta-dev scripts/check.sh
```

This builds the debug, sanitizer and release configurations and runs the unit tests, the Python oracle and
differential tests and the Aralia reference values. The web editor has its own tests (`web/README.md`).

## Reproducing the paper's tables

The records of the final benchmark run are in `bench/results/final-srv/`: part (a) VibeFTA versions, part (b)
ablation, part (c) other tools, the reruns of disturbed records (`rerun-a`, `rerun-b`, `rerun-c`), run manifests
and the tree lists with SHA-256 checksums (`trees.sha256`, `bench/samples/final-*`). The tables and figures are
computed from these records (Python 3 with numpy and matplotlib, for example in the `fta-dev` image):

```sh
export TZ=Europe/Berlin   # the load log is in server local time
python3 bench/server/final_report.py bench/results/final-srv bench/samples out/report_ac
python3 bench/server/final_figs.py out/report_ac
python3 bench/server/final_report_b.py bench/results/final-srv bench/samples out/report_b
```

Compare the output with `bench/results/final-srv/report_ac/report.md` and `report_b/report_b.md`. Running the
benchmark again needs the external benchmark sets (`scripts/fetch_benchmarks.py`, downloaded into
`benchmarks/external/`) and the tool images (`docker/`, `bench/server/build_images.sh`); the runner is
`bench/server/fq.py` with the configurations in `bench/server/configs/`. Host names and paths in the run
manifests are replaced by neutral tokens (`server`, `<home>`, `<user>`); shared-server load snapshots are not
included.

## Licences and data sources

- Code: Apache License 2.0 (`LICENSE`).
- Our data (benchmark records and reports, generated robotics trees in `bench/gen/robotics_suite`, tree lists):
  CC BY 4.0 (`LICENSE-DATA.md`).
- Third-party components: `THIRD_PARTY.md`. The Aralia models in `tests/models/aralia` are CC BY-SA 4.0;
  `bench/refs/openpra_reference.json` quotes published OpenPRA results (MIT, source given in the file).
- External benchmark sets (Coyan artifact with Aralia, FFORT, NCSU, OpenPRA synthetic models, Wang 2026 and
  others) are not included; `scripts/fetch_benchmarks.py` downloads them from their pinned sources. The
  literature models described in `benchmarks/robotics/README.md` are not included in this release.
- Competitor tools are not distributed; the Dockerfiles in `docker/` build them from their own sources.

## Citation

See `CITATION.cff` (placeholder; the paper reference will be added on publication).
