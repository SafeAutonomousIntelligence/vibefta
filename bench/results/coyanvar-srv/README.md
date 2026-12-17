# Coyan variants (December 2026)

A separate run of Coyan on the 1,288 fault trees of the paper's benchmark that Coyan can read (Galileo format),
with three settings that Coyan's author suggested comparing:

| configuration | setting |
|---|---|
| `coyan` | Coyan 089c79b + GPMC e747b54, default settings (the paper's main run used this) |
| `coyan-n` | the same with Coyan's option `-n` / `--negate-or`: if the top gate is an OR, Coyan counts the models of its negation and returns 1 - count |
| `coyan-sstd` | Coyan 089c79b with the model counter SharpSAT-TD 0c234c1 through Coyan's own SharpSAT-TD driver (`docker/coyan-sstd.Dockerfile`) |

The paper uses `coyan-n` for Coyan (Section 4.3).

## Folders

- `main/`: the run (2026-12-14/15). The same runner and rules as the paper's main run (`bench/server/fq.py`,
  `bench/server/coyanvar.sh`, configurations `bench/server/configs/coyanvar.json`): 60 s and 6 GiB per run,
  three repetitions, all configurations of a tree back to back in one slot, 8 slots on 8 physical cores. No
  tree-repetition was disturbed by foreign load. `report.md` and `summary.json` are its report
  (`bench/server/coyanvar_report.py`).
- `main2/`: a second run of `coyan` and `coyan-n` only (2026-12-15), made to check the times of `main`
  (`bench/server/coyann.sh`, `bench/server/configs/coyann.json`). Report: `report.main2.md`, `summary.main2.json`.

## Outcomes (original trees, solved in 2 of 3 repetitions with an accepted value)

| configuration | `main` | `main2` |
|---|---|---|
| `coyan` | 414 | 414 |
| `coyan-n` | 509 (6 wrong values) | 509 (6 wrong values) |
| `coyan-sstd` | 385 | - |

The six wrong values of `coyan-n` are on generated trees of the Coyan study with a top-event probability between
1e-15 and 1e-12 (relative error 0.015 % to 27 %), probably because 1 - count loses these digits in double
precision. `coyan-sstd` needs at least about 2 s per tree: Coyan's driver gives SharpSAT-TD a fixed 2 s for its
tree decomposition (`-decot 2`).

## Times

In repetitions 1 and 2 of both runs, Coyan's own clock includes time spent waiting off the processor (median
wall - CPU time 2 ms in `main`, 46 ms in `main2`, up to about 1 s), while the CPU time equals that of the paper's
main run. The waits occur when most neighbouring slots run long Coyan jobs, which happens only in a queue of
Coyan jobs alone; in the paper's main run, Coyan's neighbours were other tools. Repetition 3 runs only the trees
not already failed twice, so its neighbours are short jobs: there, default Coyan's compute time equals that of the
paper's main run (0.993 times, geometric mean over 451 trees; wall - CPU median 0.4 ms). The paper therefore
takes Coyan's times from repetition 3 of `main`.

## Reproduce the paper's numbers with Coyan -n

```sh
COYAN_N=bench/results/coyanvar-srv/main OUT=bench/analysis/out-coyan-n \
  python3 bench/analysis/analyze.py --out bench/analysis/out-coyan-n
COYAN_N=bench/results/coyanvar-srv/main OUT=bench/analysis/out-coyan-n \
  python3 bench/analysis/paper_figs/accepted_table.py
```

`COYAN_N` replaces the rows of `coyan` by `coyan-n` of this run (`bench/analysis/rules.py`, `Run._coyan_n`):
outcome by the same 2-of-3 rule, time from repetition 3, and `coyan-n` as the Coyan family's vote in the
cross-check of every tool.
