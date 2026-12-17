# Analysis of the paper's benchmark

These scripts compute every number, table and figure of the paper's benchmark from the raw records in
`bench/results/rerun-2026-12/`. They only read records; they run no fault-tree tool.

Requirements: Python 3 with numpy and matplotlib (the `fta-dev` Docker image has both). Run everything from the
repository root.

## Reproduce the numbers

```sh
python3 bench/analysis/analyze.py
```

or in Docker:

```sh
docker run --rm -v "$PWD":/work -w /work fta-dev python3 bench/analysis/analyze.py
```

This takes about 10 s and writes to `bench/analysis/out/`:

- `summary.json`: every number, key -> {value, unit, src}; ratios also with a 95 % confidence interval;
- `report.md`: all analyses as tables (outcomes per tool and tree set, adjudication of wrong values, solved
  within a time limit, time ratios by size, fresh vs original trees, ablations, single orders, time per step,
  memory, machine load);
- `tables_rerun/*.tex` and `figs_rerun/*.pdf`: tables and figures of the analysis.

The reference output of this command is in `bench/results/rerun-2026-12/analysis/` (`summary.json`,
`report.md`). Apart from the time stamps, a run gives the same numbers; with another numpy version a few
averages may differ in the last digits (about 1e-15 relative).

The headline numbers:

```sh
python3 -c "
import json; n = json.load(open('bench/analysis/out/summary.json'))['numbers']; v = lambda k: n[k]['value']
print('VibeFTA original', v('outcomes.original.V.solved'), 'of', v('outcomes.original.trees'))
print('VibeFTA all', sum(v('outcomes.%s.V.solved' % g) for g in ('original', 'fresh', 'ccfx')), 'of',
      sum(v('outcomes.%s.trees' % g) for g in ('original', 'fresh', 'ccfx')))
print('SCRAM original', v('outcomes.original.scram.solved'), 'of', v('outcomes.original.trees'))"
```

```text
VibeFTA original 730 of 1122
VibeFTA all 904 of 1458
SCRAM original 620 of 1122
```

In `summary.json` the group `fresh` holds the 210 fresh trees and the 32 CCF-expanded fresh trees (242), and
`ccfx` the 94 CCF-expanded original trees. The paper counts the 32 with the CCF-expanded trees: fresh 210 (VibeFTA
solves 84), CCF-expanded 126 (VibeFTA solves 90).

## Figures and tables of the paper

`paper_figs/` has one script per figure or table of the paper. Run `analyze.py` first (some scripts compare
their numbers with its `summary.json` and print `ok` or `DIFF`), then, for example:

```sh
python3 bench/analysis/paper_figs/solved_vs_time.py
python3 bench/analysis/paper_figs/outcomes_table.py
python3 bench/analysis/paper_figs/readme_benchmark.py      # docs/img/benchmark.png
```

Figures go to `bench/analysis/out/figs/`, tables to `bench/analysis/out/tables_rerun/`. `ablation_simple.py`
writes `ablation_simple.json`, which `ablation_simple_tex.py` turns into the ablation table. `libs_ms.py`
(BDD packages) reads the replay records in `bench/results/bdd-replay/` and `bench/results/bdd-phase2/`.
Environment variables: `RECORDS` (records folder), `OUT` (output folder).

## Coyan with -n

The paper gives Coyan's results with its option `-n`, from a separate run (`bench/results/coyanvar-srv/`, see its
`README.md`). Without `COYAN_N`, the scripts give Coyan with its default settings from the main run. With it:

```sh
export COYAN_N=bench/results/coyanvar-srv/main OUT=bench/analysis/out-coyan-n
python3 bench/analysis/analyze.py --out $OUT
python3 bench/analysis/paper_figs/accepted_table.py
python3 bench/analysis/paper_figs/solved_vs_time.py
python3 bench/analysis/paper_figs/timing_all_tools.py
```

`outcomes_table.py` stops with an assertion under `COYAN_N`: it assumes that only XFTA returns wrong values, and
Coyan with `-n` returns six.

## Inputs

- `bench/results/rerun-2026-12/`: the records (see its `README.md`).
- `bench/samples/final-*.tsv`, `bench/samples/rerun-*.tsv`: the tree lists with their numbers of basic events;
  `bench/samples/rerun-acts.json`: the trees on which each simplification acts (for the ablations).
- `bench/results/rerun-2026-12/disturbances.md`: the disturbance log of the run.
- `bench/results/final-srv/report_ac/summary.json`: the earlier final run, for a consistency check (section 16 of
  the report).

The study of module orders behind the heuristic H6 rsloan-span (paper, Section 3.5) is not part of this release.

## Rules

`rules.py` (docstring) holds the rules: 60 s and 6 GiB per tree; a tree counts as solved if it is solved in 2 of
3 repetitions, with the median time; each tool's own clock; the reference value of a tree is a value on which at
least two other solver families agree within a relative difference of 1e-4, and a value that fails this check
counts as not solved; ratios are geometric means of per-tree ratios with a 2,000-resample bootstrap (seed 1);
size bins below 300, 300 to 999, and 1,000 or more basic events. A tree-repetition that overlaps a foreign-load
window (load.tsv, or `disturbances.md`) is discarded and replaced by its rerun (`rerun-main/`).
