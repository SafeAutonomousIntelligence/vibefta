# Records of the paper's benchmark (run of 2026-12-02 to 2026-12-07)

Raw records of the benchmark reported in the paper: 1,458 fault trees (1,122 original, 210 fresh, 126
CCF-expanded), seven tools and VibeFTA's ablation and single-order configurations, three repetitions, 60 s and
6 GiB per run, on one AMD Ryzen 9 7950X server (8 runs in parallel on separate cores). The analysis is in
`bench/analysis/` (see its `README.md`); data licence CC BY 4.0 (`LICENSE-DATA.md`).

The VibeFTA binary of the run was built from the same engine source as VibeFTA 1.0; the release only changed
the version string (the records still show the development version `0.1.0-dev`).

## Folders

| Folder | What |
|---|---|
| `main/` | part main: every configuration on every tree, 3 repetitions (88,008 records) |
| `rerun-main/` | reruns of the 45 tree-repetitions of part main that overlapped a foreign-load window (an automatic system update on the server) |
| `check/` | part check: 98 trees, VibeFTA and four tools, as a check of the main part |
| `analysis/` | reference output of `bench/analysis/analyze.py` (`summary.json`, `report.md`) |
| `disturbances.md` | disturbances seen by the routine checks during the run, with the decision for each |

## Files of a part

| File | What |
|---|---|
| `<config>.jsonl.gz` | one JSON record per run of a configuration on a tree and repetition: status, reason, probability (`prob`), compute time (`compute_s`, the tool's own clock), wall and CPU time, peak RSS, CPU, start and end time, VibeFTA's step times (`t`) and counters (`stats`) |
| `jobs.json.gz` | the frozen job list: configurations (tool, image, command), trees, units and their order |
| `manifest.json` | machine, CPU sets, limits, settings, tool images, seeds, start and end of the run |
| `vibefta-configs.json` | the VibeFTA configurations (options of the ablations and single orders) |
| `trees.sha256` | SHA-256 of every input file given to the tools |
| `load.tsv` | machine load every 30 s (column 3, the logged-in users, removed; foreign processes as `other:<cpu %>:-`) |
| `warmup.jsonl.gz`, `filler.jsonl.gz`, `startup.jsonl.gz` | warm-up runs, filler runs on idle slots, container start-up times (not counted) |
| `invocations.jsonl.gz`, `fq.log.gz` | start of the runner and its log |

Configurations: `V` (VibeFTA 1.0 defaults), `A-*` (ablations: `A-P9`, `A-P7`, `A-P8`, `A-P6` switch off S2, S3, S4
and S6, `A-pre` reverses the S2-first rule: first without S2 at 2^18 nodes), `O-*` (one ordering heuristic instead of the heuristic race), `S-topo`
(SCRAM's ordering rule in VibeFTA), `scram`, `scram-cpp`, `scram-size` (BDD sizes only),
`praxis`, `praxis-best`, `storm-t` (Storm-dft), `coyan`, `coyan-d4`, `xfta`. The tool images are described in
`docker/` and `bench/server/`; the runner is `bench/server/fq.py` with `bench/server/configs/rerun-main.json` and
`rerun-check.json`.

The trees: the original sets are fetched by `scripts/fetch_benchmarks.py` (not redistributed here), the
Robotics trees are in `bench/gen/robotics_suite/`, the fresh trees in `bench/gen/fresh/` and the CCF-expanded
fresh trees in `bench/gen/fresh_ccfx/`; the tree lists are `bench/samples/final-*.tsv` and
`bench/samples/rerun-*.tsv`.

Large files are gzip-compressed; the analysis reads them directly.
